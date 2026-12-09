"""Fast-iteration carry v1 backtests, implementing `fast-iter-carry-v1-registration.md` exactly.

Idea A: delta-neutral funding carry on BTC/ETH/SOL USDT perps.
Idea B: quarterly basis on BTC/ETH USDT quarterlies, held to expiry.

Each period is simulated independently, starting flat. A position still open at the period end is closed at the
last bar's close, and exit costs are charged. Fixed notional N = 1 per trade (no compounding); sleeve capital is 1.5N.

Usage:
    python -m research.fast_iter_carry_v1 --period design    # code checks only; rules are fixed
    python -m research.fast_iter_carry_v1 --period holdout   # scored once
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean

DATA = Path(__file__).resolve().parents[1] / "data/free-crypto-20261122"
HOUR = 3_600_000
DAY = 24 * HOUR

# ---- registered constants (do not tune) ----
SPOT_FEE, PERP_FEE, SLIPPAGE = 0.0010, 0.0005, 0.0002
SPOT_FILL, PERP_FILL = SPOT_FEE + SLIPPAGE, PERP_FEE + SLIPPAGE
BASE_ROUND_TRIP = 2 * (SPOT_FILL + PERP_FILL)  # 0.0038
STRESS = 2.0
CAPITAL_PER_NOTIONAL = 1.5
A_ENTRY_S7 = 0.0038
A_EXIT_S3 = 0.0
B_MIN_BASIS = 0.0076
LIQUIDATION_MULTIPLE = 1.45
PERIODS = {
    "design": (datetime(2021, 1, 1, tzinfo=timezone.utc), datetime(2024, 1, 1, tzinfo=timezone.utc)),
    "holdout": (datetime(2024, 1, 1, tzinfo=timezone.utc), datetime(2026, 11, 1, tzinfo=timezone.utc)),
}
A_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
B_BASES = ("BTCUSDT", "ETHUSDT")
PASS = {"min_quarters_positive": 7, "max_drawdown": 0.10, "a_min_trades": 6, "b_min_positions": 10}


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


# ---------------------------------------------------------------- loading
def _csv_rows(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        text = archive.read(archive.namelist()[0]).decode()
    rows = list(csv.reader(io.StringIO(text)))
    return [r for r in rows if r and r[0][:1].isdigit()]


def _norm_ms(value: str) -> int:
    t = int(value)
    return t // 1000 if t > 10**14 else t  # spot archives switched to microseconds in 2025


@dataclass
class Bars:
    """Hourly OHLC keyed by bar open time (ms). Missing hours carry the previous close forward."""
    o: dict[int, float] = field(default_factory=dict)
    h: dict[int, float] = field(default_factory=dict)
    l: dict[int, float] = field(default_factory=dict)
    c: dict[int, float] = field(default_factory=dict)

    @property
    def first(self) -> int:
        return min(self.o)

    @property
    def last(self) -> int:
        return max(self.o)

    def get(self, t: int) -> tuple[float, float, float, float] | None:
        if t in self.o:
            return self.o[t], self.h[t], self.l[t], self.c[t]
        prior = t - HOUR
        while prior >= self.first and prior not in self.c and t - prior <= 7 * DAY:
            prior -= HOUR
        if prior in self.c:
            px = self.c[prior]
            return px, px, px, px
        return None


def load_bars(directory: Path) -> Bars:
    bars = Bars()
    for path in sorted(directory.glob("*.zip")):
        for r in _csv_rows(path):
            t = _norm_ms(r[0])
            bars.o[t], bars.h[t], bars.l[t], bars.c[t] = float(r[1]), float(r[2]), float(r[3]), float(r[4])
    return bars


def load_funding(directory: Path) -> list[tuple[int, float]]:
    events = []
    for path in sorted(directory.glob("*.zip")):
        events += [(int(r[0]), float(r[2])) for r in _csv_rows(path)]
    return sorted(set(events))


def load_tbill(directory: Path) -> dict[date, float]:
    """13-week coupon-equivalent yield (decimal) by date."""
    out = {}
    for path in sorted(directory.glob("daily_treasury_bill_rates_*.csv")):
        with path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                value = (row.get("13 WEEKS COUPON EQUIVALENT") or "").strip()
                if value:
                    out[datetime.strptime(row["Date"], "%m/%d/%Y").date()] = float(value) / 100
    return out


# ---------------------------------------------------------------- shared accounting
def fill_cost(price: float, qty: float, per_fill: float, stress: float) -> float:
    return price * qty * per_fill * stress


@dataclass
class Sleeve:
    """Hourly equity (PnL per unit notional), both legs marked at the bar close (amendment 2)."""
    equity: dict[int, float] = field(default_factory=dict)
    trades: list[dict] = field(default_factory=list)
    liquidations: int = 0


def quarter_starts(start: datetime, end: datetime) -> list[datetime]:
    out, q = [], datetime(start.year, 3 * ((start.month - 1) // 3) + 1, 1, tzinfo=timezone.utc)
    while q <= end:
        out.append(q)
        q = datetime(q.year + (q.month == 10), (q.month + 2) % 12 + 1, 1, tzinfo=timezone.utc)
    return out


def summarize(sleeves: list[Sleeve], start: datetime, end: datetime, hurdle: float | None) -> dict:
    hours = range(ms(start), ms(end), HOUR)
    curve = []
    for t in hours:
        curve.append(mean(s.equity.get(t, 0.0) for s in sleeves) / CAPITAL_PER_NOTIONAL)
    peak, max_dd = 0.0, 0.0
    for value in curve:
        peak = max(peak, value)
        max_dd = max(max_dd, peak - value)
    years = len(curve) / (24 * 365.25)
    final = curve[-1] if curve else 0.0
    quarters = []
    bounds = [q for q in quarter_starts(start, end) if start <= q <= end]
    for a, b in zip(bounds, bounds[1:]):
        ia, ib = (ms(a) - ms(start)) // HOUR, (ms(b) - ms(start)) // HOUR
        before = curve[ia - 1] if ia > 0 else 0.0
        quarters.append({"quarter": f"{a.year}Q{(a.month - 1) // 3 + 1}", "return": round(curve[ib - 1] - before, 6)})
    trades = [t for s in sleeves for t in s.trades]
    return {
        "annualized_return": round(final / years, 6) if years else 0.0,
        "total_return": round(final, 6),
        "hurdle_annual": round(hurdle, 6) if hurdle is not None else None,
        "max_drawdown": round(max_dd, 6),
        "quarters_positive": sum(q["return"] > 0 for q in quarters),
        "quarters_total": len(quarters),
        "quarters": quarters,
        "liquidations": sum(s.liquidations for s in sleeves),
        "trades": len(trades),
        "trade_log": trades,
    }


# ---------------------------------------------------------------- Idea A
def simulate_a(spot: Bars, perp: Bars, mark: Bars, funding: list[tuple[int, float]],
               start: int, end: int, stress: float) -> Sleeve:
    sleeve = Sleeve()
    signals = {}  # next bar open time -> (S7, S3) observed at the funding timestamp
    pos = None
    realized = 0.0
    # Signals are evaluated at each funding timestamp inside the period, using trailing history.
    window = [(t, r) for t, r in funding if start - 7 * DAY < t < end]
    for t, _ in window:
        if t < start:
            continue
        s7 = sum(r for u, r in window if t - 7 * DAY < u <= t)
        s3 = sum(r for u, r in window if t - 3 * DAY < u <= t)
        signals[(t // HOUR + 1) * HOUR] = (s7, s3)
    funding_bar: dict[int, list[tuple[int, float]]] = {}
    for t, r in funding:
        if start <= t < end:
            funding_bar.setdefault((t // HOUR) * HOUR, []).append((t, r))
    for t in range(start, end, HOUR):
        sp, pp, mk = spot.get(t), perp.get(t), mark.get(t)
        if sp is None or pp is None:  # only before a symbol's first bar; nothing can be open
            sleeve.equity[t] = realized
            continue
        # 1) act on the signal from the previous funding timestamp, at this bar's open
        if t in signals:
            s7, s3 = signals[t]
            if pos is None and s7 > A_ENTRY_S7:
                q = 1.0 / sp[0]
                cost = fill_cost(sp[0], q, SPOT_FILL, stress) + fill_cost(pp[0], q, PERP_FILL, stress)
                pos = {"q": q, "spot_in": sp[0], "perp_in": pp[0], "entry_t": t, "funding": 0.0, "costs": cost}
            elif pos is not None and s3 < A_EXIT_S3:
                realized += _close_a(sleeve, pos, sp[0], pp[0], t, stress)
                pos = None
        # 2) funding events inside this bar, paid to the short while open
        if pos is not None and t in funding_bar:
            for ft, rate in funding_bar[t]:
                if ft >= pos["entry_t"]:
                    mark_px = (mk or pp)[0]
                    pos["funding"] += rate * pos["q"] * mark_px
        # 3) hourly mark: both legs at the bar close (amendment 2); liquidation still uses the short-leg high
        if pos is not None:
            short_high = (mk or pp)[1]
            if short_high > pos["perp_in"] * LIQUIDATION_MULTIPLE and not pos.get("liquidated"):
                pos["liquidated"] = True
                sleeve.liquidations += 1
            unreal = pos["q"] * (sp[3] - pos["spot_in"]) + pos["q"] * (pos["perp_in"] - pp[3])
            sleeve.equity[t] = realized + unreal + pos["funding"] - pos["costs"]
        else:
            sleeve.equity[t] = realized
    if pos is not None:
        last = end - HOUR
        sp, pp = spot.get(last), perp.get(last)
        realized += _close_a(sleeve, pos, sp[3], pp[3], last, stress, at_period_end=True)
        sleeve.equity[last] = realized
    return sleeve


def _close_a(sleeve: Sleeve, pos: dict, spot_px: float, perp_px: float, t: int, stress: float,
             at_period_end: bool = False) -> float:
    q = pos["q"]
    exit_cost = fill_cost(spot_px, q, SPOT_FILL, stress) + fill_cost(perp_px, q, PERP_FILL, stress)
    price_pnl = q * (spot_px - pos["spot_in"]) + q * (pos["perp_in"] - perp_px)
    pnl = price_pnl + pos["funding"] - pos["costs"] - exit_cost
    sleeve.trades.append({
        "entry": _iso(pos["entry_t"]), "exit": _iso(t), "days": round((t - pos["entry_t"]) / DAY, 2),
        "funding": round(pos["funding"], 6), "price_pnl": round(price_pnl, 6),
        "costs": round(pos["costs"] + exit_cost, 6), "pnl": round(pnl, 6), "closed_at_period_end": at_period_end,
    })
    return pnl


# ---------------------------------------------------------------- Idea B
def quarterly_contracts(base: str) -> list[tuple[str, date]]:
    out = []
    for d in sorted((DATA / "binance/um/klines_1h").glob(f"{base}_*")):
        out.append((d.name, datetime.strptime(d.name.split("_")[1], "%y%m%d").date()))
    return sorted(out, key=lambda x: x[1])


def simulate_b(base: str, spot: Bars, index: Bars, start: int, end: int, stress: float,
               contracts: list[tuple[str, date, Bars]] | None = None) -> Sleeve:
    sleeve = Sleeve()
    if contracts is None:
        contracts = [(name, exp, load_bars(DATA / "binance/um/klines_1h" / name)) for name, exp in quarterly_contracts(base)]
    realized = 0.0
    plans = []
    for i, (name, expiry, fut) in enumerate(contracts):
        prev_expiry = contracts[i - 1][1] if i else expiry - timedelta(days=91)
        entry_t = ms(datetime.combine(prev_expiry + timedelta(days=1), datetime.min.time(), timezone.utc) + timedelta(hours=8))
        entry_t = max(entry_t, fut.first)
        settle_t = ms(datetime.combine(expiry, datetime.min.time(), timezone.utc) + timedelta(hours=7))
        if start <= entry_t < end:
            plans.append((name, entry_t, settle_t, fut))
    plans.sort(key=lambda p: p[1])
    plan_i, pos = 0, None
    for t in range(start, end, HOUR):
        if pos is None and plan_i < len(plans) and t >= plans[plan_i][1]:
            name, entry_t, settle_t, fut = plans[plan_i]
            plan_i += 1
            sp, fp = spot.get(t), fut.get(t)
            if sp and fp and fp[0] / sp[0] - 1 > B_MIN_BASIS:
                q = 1.0 / sp[0]
                cost = fill_cost(sp[0], q, SPOT_FILL, stress) + fill_cost(fp[0], q, PERP_FILL, stress)
                pos = {"name": name, "q": q, "spot_in": sp[0], "fut_in": fp[0], "entry_t": t, "settle_t": settle_t,
                       "fut": fut, "costs": cost, "basis_in": fp[0] / sp[0] - 1}
            else:
                sleeve.trades.append({"contract": name, "entered": False,
                                      "basis_in": round(fp[0] / sp[0] - 1, 6) if sp and fp else None})
        if pos is not None and t >= pos["settle_t"]:
            sp, ix = spot.get(pos["settle_t"]), index.get(pos["settle_t"])
            realized += _close_b(sleeve, pos, sp[3], ix[3], pos["settle_t"], stress)
            pos = None
        if pos is not None:
            sp, fp = spot.get(t), pos["fut"].get(t)
            if fp is None:  # quarterly bars can be sparse late in life; fall back to spot for the mark
                fp = sp
            if fp[1] > pos["fut_in"] * LIQUIDATION_MULTIPLE and not pos.get("liquidated"):
                pos["liquidated"] = True
                sleeve.liquidations += 1
            unreal = pos["q"] * (sp[3] - pos["spot_in"]) + pos["q"] * (pos["fut_in"] - fp[3])
            sleeve.equity[t] = realized + unreal - pos["costs"]
        else:
            sleeve.equity[t] = realized
    if pos is not None:
        last = end - HOUR
        sp, fp = spot.get(last), pos["fut"].get(last) or spot.get(last)
        realized += _close_b(sleeve, pos, sp[3], fp[3], last, stress, at_period_end=True)
        sleeve.equity[last] = realized
    return sleeve


def _close_b(sleeve: Sleeve, pos: dict, spot_px: float, fut_px: float, t: int, stress: float,
             at_period_end: bool = False) -> float:
    q = pos["q"]
    exit_cost = fill_cost(spot_px, q, SPOT_FILL, stress) + fill_cost(fut_px, q, PERP_FILL, stress)
    price_pnl = q * (spot_px - pos["spot_in"]) + q * (pos["fut_in"] - fut_px)
    pnl = price_pnl - pos["costs"] - exit_cost
    sleeve.trades.append({
        "contract": pos["name"], "entered": True, "entry": _iso(pos["entry_t"]), "exit": _iso(t),
        "basis_in": round(pos["basis_in"], 6), "price_pnl": round(price_pnl, 6),
        "costs": round(pos["costs"] + exit_cost, 6), "pnl": round(pnl, 6), "closed_at_period_end": at_period_end,
    })
    return pnl


def _iso(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


# ---------------------------------------------------------------- run
def evaluate(result: dict, idea: str) -> dict:
    min_trades = PASS["a_min_trades"] if idea == "A" else PASS["b_min_positions"]
    checks = {
        "beats_tbill": result["hurdle_annual"] is not None and result["annualized_return"] > result["hurdle_annual"],
        "quarters_positive": result["quarters_positive"] >= PASS["min_quarters_positive"],
        "max_drawdown": result["max_drawdown"] <= PASS["max_drawdown"],
        "no_liquidations": result["liquidations"] == 0,
        "min_activity": result["trades"] >= min_trades,
    }
    return {"checks": checks, "pass": all(checks.values())}


def run(period: str, data: Path = DATA) -> dict:
    start_dt, end_dt = PERIODS[period]
    start, end = ms(start_dt), ms(end_dt)
    tbill = load_tbill(data / "treasury")
    hurdle_values = [v for d, v in tbill.items() if start_dt.date() <= d < end_dt.date()]
    hurdle = mean(hurdle_values) if hurdle_values else None
    out = {"period": period, "start": start_dt.isoformat(), "end": end_dt.isoformat(), "ideas": {}}
    a_data = {s: (load_bars(data / f"binance/spot/klines_1h/{s}"), load_bars(data / f"binance/um/klines_1h/{s}"),
                  load_bars(data / f"binance/um/markPriceKlines_1h/{s}"), load_funding(data / f"binance/um/fundingRate/{s}"))
              for s in A_SYMBOLS}
    b_data = {b: (a_data[b][0], load_bars(data / f"binance/um/indexPriceKlines_1h/{b}"),
                  [(n, e, load_bars(data / "binance/um/klines_1h" / n)) for n, e in quarterly_contracts(b)])
              for b in B_BASES}
    for stress in (1.0, STRESS):
        label = "stress_2x" if stress == STRESS else "base_1x"
        sleeves_a = {s: simulate_a(*a_data[s], start, end, stress) for s in A_SYMBOLS}
        sleeves_b = {b: simulate_b(b, b_data[b][0], b_data[b][1], start, end, stress, b_data[b][2]) for b in B_BASES}
        for idea, sleeves in (("A", sleeves_a), ("B", sleeves_b)):
            res = summarize(list(sleeves.values()), start_dt, end_dt, hurdle)
            if idea == "B":
                res["trades"] = sum(1 for s in sleeves.values() for t in s.trades if t.get("entered"))
            res["per_sleeve"] = {k: summarize([v], start_dt, end_dt, hurdle)["annualized_return"] for k, v in sleeves.items()}
            if stress == STRESS:
                res["decision"] = evaluate(res, idea)
            out["ideas"].setdefault(idea, {})[label] = res
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--period", choices=sorted(PERIODS), required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = run(args.period)
    path = args.out or Path(__file__).parent / f"results/fast-iter-carry-v1-{args.period}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1))
    for idea, by_stress in result["ideas"].items():
        for label, res in by_stress.items():
            line = (f"{idea} {label}: ann {res['annualized_return']:+.2%} vs T-bill {res['hurdle_annual'] or 0:.2%} | "
                    f"maxDD {res['max_drawdown']:.2%} | quarters +{res['quarters_positive']}/{res['quarters_total']} | "
                    f"trades {res['trades']} | liq {res['liquidations']} | per sleeve "
                    + ", ".join(f"{k} {v:+.2%}" for k, v in res["per_sleeve"].items()))
            if "decision" in res:
                line += f" | {'PASS' if res['decision']['pass'] else 'FAIL'} {res['decision']['checks']}"
            print(line)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
