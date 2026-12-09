"""S1 basis scanner v1: implements `basis-scanner-v1-rules.md`. Read-only; never places orders.

    python -m research.basis_scanner_v1            # live scan (Binance, Bybit, Deribit public APIs)
    python -m research.basis_scanner_v1 --replay   # historical trigger frequency on downloaded Binance data
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# ---- fixed rules (do not tune) ----
# Signal costs and capital multiples follow basis-carry-v1-registration.md (holdout PASS 2026-11-29):
# 0.30% base round trip at the 2x stress, 1.0x capital on the inverse venue (coin collateral), 1.5x on linear venues.
ROUND_TRIP_COST = 0.006
CAPITAL_MULTIPLE = {"deribit": 1.0, "binance": 1.5, "bybit": 1.5}
RISK_PREMIUM = 0.03
MIN_DAYS = 30
ASSETS = ("BTC", "ETH")
DAY_MS = 86_400_000

OUT_DIR = Path(__file__).resolve().parents[1] / "data/basis_scanner"
# Treasury moved its CSVs on 2026-12-01; the old daily-treasury-rates.csv/{year}/all URL now returns 404.
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rate-archives/bill-rates-{year}.csv")
USER_AGENT = "research-template-scanner/1.0"


@dataclass
class Quote:
    venue: str
    contract: str
    asset: str
    expiry_ms: int
    mark: float
    index: float


def net_annualized(basis: float, days: float, venue: str = "deribit") -> float:
    return (basis - ROUND_TRIP_COST) * 365 / days / CAPITAL_MULTIPLE[venue]


def evaluate(quotes: list[Quote], now_ms: int, tbill: float) -> list[dict]:
    hurdle = tbill + RISK_PREMIUM
    rows = []
    for q in quotes:
        days = (q.expiry_ms - now_ms) / DAY_MS
        if days < MIN_DAYS or q.index <= 0:
            continue
        basis = q.mark / q.index - 1
        net = net_annualized(basis, days, q.venue)
        rows.append({**asdict(q), "days": round(days, 1), "basis": round(basis, 6),
                     "gross_annualized": round(basis * 365 / days, 6), "net_annualized": round(net, 6),
                     "hurdle": round(hurdle, 6), "candidate": net >= hurdle})
    return sorted(rows, key=lambda r: -r["net_annualized"])


# ---------------------------------------------------------------- venue parsing (pure)
def parse_binance(exchange_info: dict, premium: dict[str, dict]) -> list[Quote]:
    out = []
    for s in exchange_info.get("symbols", []):
        if s.get("contractType") not in ("CURRENT_QUARTER", "NEXT_QUARTER") or s.get("status") != "TRADING":
            continue
        asset = s["symbol"].split("USDT")[0]
        p = premium.get(s["symbol"])
        if asset in ASSETS and p:
            out.append(Quote("binance", s["symbol"], asset, int(s["deliveryDate"]), float(p["markPrice"]), float(p["indexPrice"])))
    return out


def parse_bybit(tickers: dict) -> list[Quote]:
    out = []
    for t in tickers.get("result", {}).get("list", []):
        delivery = int(t.get("deliveryTime") or 0)
        asset = t["symbol"].split("USDT")[0]
        if delivery and asset in ASSETS and "-" in t["symbol"]:
            out.append(Quote("bybit", t["symbol"], asset, delivery, float(t["markPrice"]), float(t["indexPrice"])))
    return out


def parse_deribit(asset: str, instruments: dict, summaries: dict) -> list[Quote]:
    expiry = {i["instrument_name"]: i["expiration_timestamp"] for i in instruments.get("result", [])
              if i.get("settlement_period") != "perpetual"}
    out = []
    for s in summaries.get("result", []):
        name = s["instrument_name"]
        if name in expiry and s.get("mark_price") and s.get("estimated_delivery_price"):
            out.append(Quote("deribit", name, asset, int(expiry[name]), float(s["mark_price"]), float(s["estimated_delivery_price"])))
    return out


def parse_tbill_csv(text: str) -> dict[date, float]:
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        value = (row.get("13 WEEKS COUPON EQUIVALENT") or "").strip()
        if value:
            out[datetime.strptime(row["Date"], "%m/%d/%Y").date()] = float(value) / 100
    return out


# ---------------------------------------------------------------- network
def _get(url: str) -> dict | str:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=30) as r:
        body = r.read().decode()
    return body if url.startswith("https://home.treasury.gov") else json.loads(body)


def fetch_quotes() -> tuple[list[Quote], dict[str, str]]:
    quotes, errors = [], {}
    try:
        info = _get("https://fapi.binance.com/fapi/v1/exchangeInfo")
        symbols = [s["symbol"] for s in info["symbols"] if s.get("contractType") in ("CURRENT_QUARTER", "NEXT_QUARTER")]
        premium = {sym: _get(f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={sym}") for sym in symbols}
        quotes += parse_binance(info, premium)
    except Exception as exc:  # one venue failing must not hide the others
        errors["binance"] = str(exc)
    try:
        quotes += parse_bybit(_get("https://api.bybit.com/v5/market/tickers?category=linear"))
    except Exception as exc:
        errors["bybit"] = str(exc)
    for asset in ASSETS:
        try:
            base = "https://www.deribit.com/api/v2/public"
            quotes += parse_deribit(asset, _get(f"{base}/get_instruments?currency={asset}&kind=future"),
                                    _get(f"{base}/get_book_summary_by_currency?currency={asset}&kind=future"))
        except Exception as exc:
            errors[f"deribit_{asset}"] = str(exc)
    return quotes, errors


def latest_tbill(today: date) -> tuple[date, float]:
    try:
        rates = parse_tbill_csv(_get(TREASURY.format(year=today.year)))
    except urllib.error.HTTPError:  # early January: this year's file may not exist yet
        rates = {}
    if not rates:
        rates = parse_tbill_csv(_get(TREASURY.format(year=today.year - 1)))
    day = max(rates)
    return day, rates[day]


def scan() -> dict:
    now = datetime.now(timezone.utc)
    tbill_day, tbill = latest_tbill(now.date())
    quotes, errors = fetch_quotes()
    rows = evaluate(quotes, int(now.timestamp() * 1000), tbill)
    return {"scanned_at": now.isoformat().replace("+00:00", "Z"), "tbill_13w": tbill, "tbill_date": tbill_day.isoformat(),
            "hurdle": tbill + RISK_PREMIUM, "candidates": sum(r["candidate"] for r in rows), "rows": rows, "errors": errors}


# ---------------------------------------------------------------- historical replay (information only)
def replay() -> dict:
    from research.fast_iter_carry_v1 import DATA, load_bars, load_tbill, quarterly_contracts, ms
    tbill = load_tbill(DATA / "treasury")
    days_fired, days_total, by_quarter, best = 0, 0, {}, []
    spots = {a: load_bars(DATA / f"binance/spot/klines_1h/{a}USDT") for a in ASSETS}
    contracts = {a: [(n, e, load_bars(DATA / "binance/um/klines_1h" / n)) for n, e in quarterly_contracts(f"{a}USDT")] for a in ASSETS}
    day = date(2021, 1, 1)
    while day <= date(2026, 10, 31):
        t = ms(datetime.combine(day, datetime.min.time(), timezone.utc) + timedelta(hours=8))
        rate = next((tbill[d] for d in (day - timedelta(days=k) for k in range(10)) if d in tbill), None)
        if rate is not None:
            days_total += 1
            quotes = []
            for a in ASSETS:
                spot = spots[a].o.get(t)
                for name, expiry, bars in contracts[a]:
                    if spot and t in bars.o:
                        exp_ms = ms(datetime.combine(expiry, datetime.min.time(), timezone.utc) + timedelta(hours=8))
                        quotes.append(Quote("binance", name, a, exp_ms, bars.o[t], spot))
            rows = [r for r in evaluate(quotes, t, rate) if r["candidate"]]
            if rows:
                days_fired += 1
                q = f"{day.year}Q{(day.month - 1) // 3 + 1}"
                by_quarter[q] = by_quarter.get(q, 0) + 1
                top = rows[0]
                best.append({"date": day.isoformat(), "contract": top["contract"], "net_annualized": top["net_annualized"],
                             "hurdle": top["hurdle"]})
        day += timedelta(days=1)
    return {"days_checked": days_total, "days_with_candidate": days_fired, "share": round(days_fired / days_total, 4),
            "candidate_days_by_quarter": by_quarter,
            "top_examples": sorted(best, key=lambda r: -r["net_annualized"])[:10]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        result = replay()
        path = Path(__file__).parent / "results/basis-scanner-v1-replay.json"
        path.write_text(json.dumps(result, indent=1))
        print(json.dumps({k: v for k, v in result.items() if k != "top_examples"}, indent=1))
        print("top examples:", *result["top_examples"][:5], sep="\n  ")
        return
    result = scan()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "latest.json").write_text(json.dumps(result, indent=1))
    print(f"T-bill 13w {result['tbill_13w']:.2%} ({result['tbill_date']}) → hurdle {result['hurdle']:.2%} | "
          f"candidates: {result['candidates']}")
    for r in result["rows"]:
        print(f"  {'CANDIDATE' if r['candidate'] else '         '} {r['venue']:8} {r['contract']:16} {r['days']:6.0f}d "
              f"basis {r['basis']:+.2%} gross {r['gross_annualized']:+.2%} net {r['net_annualized']:+.2%}")
    if result["errors"]:
        print("errors:", result["errors"])


if __name__ == "__main__":
    main()
