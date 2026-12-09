"""Hyperliquid funding carry v1 backtest, implementing `hyperliquid-funding-carry-v1-registration.md` exactly.

Long spot + short Hyperliquid perp on BTC, ETH, SOL. Hyperliquid hourly funding; Binance 1h spot klines (long leg)
and USDⓈ-M mark-price klines (short leg) stand in for prices.

Units: each sleeve has capital 1.0. A position uses it all: spot notional N plus short margin N/2, so N = 1/1.5.
Idle capital earns the daily T-bill rate, accrued hourly. Fixed notional per entry (no compounding).

Interpretations fixed in code before the holdout run (disclosed in the result):
- S7 and S3 are time windows (trailing 7 and 3 days). Funding is hourly from 2023-06-08, so in the holdout these are
  exactly the last 168 and 72 hourly rates.
- Funding stamped at the top of hour T pays positions held through the hour before T, so a position entered at the
  open of bar T first earns funding at T + 1h.
- Rule 1 counts signal entries only; a rebalance reopen is not a new entry. Rebalance segments are separate round
  trips for rule 6.
- Rule 4 uses the registered portfolio (idle cash earning T-bills). The strategy-only quarter count is reported too.

Usage:
    python -m research.hyperliquid_funding_carry_v1 --period design    # code checks only; rules are fixed
    python -m research.hyperliquid_funding_carry_v1 --period holdout   # scored once
"""
from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import mean

from research.fast_iter_carry_v1 import DAY, HOUR, Bars, _iso, load_bars, load_tbill, ms, quarter_starts

DATA = Path(__file__).resolve().parents[1] / "data/free-crypto-20261122"
OUT = Path(__file__).resolve().parent / "results"
COINS = ("BTC", "ETH", "SOL")
SPOT_FILL = 0.0010 + 0.0002   # conservative spot taker + slippage
PERP_FILL = 0.00045 + 0.0002  # Hyperliquid perp taker + slippage
BASE_ROUND_TRIP = 2 * (SPOT_FILL + PERP_FILL)  # 0.0037
STRESS = 2.0
CAPITAL_MULTIPLE = 1.5
NOTIONAL = 1 / CAPITAL_MULTIPLE
ENTRY_S7 = 0.0037
EXIT_S3 = 0.0
REBALANCE_MULTIPLE = 1.30
LIQUIDATION_MULTIPLE = 1.45
HOURS_PER_YEAR = 24 * 365.25
PERIODS = {
    "design": (datetime(2023, 5, 12, tzinfo=timezone.utc), datetime(2025, 1, 1, tzinfo=timezone.utc)),
    "holdout": (datetime(2025, 1, 1, tzinfo=timezone.utc), datetime(2026, 11, 1, tzinfo=timezone.utc)),
}
PASS = {"min_entries": 6, "min_excess": 0.03, "min_quarters_positive": 5, "max_drawdown": 0.10}


def load_hl_funding(path: Path) -> list[tuple[int, float]]:
    return sorted({(int(r["time"]), float(r["fundingRate"])) for r in json.loads(path.read_text())})


class TbillCurve:
    """Daily 13-week coupon-equivalent yield, carried forward over weekends and holidays."""

    def __init__(self, rates: dict[date, float]):
        self.days = sorted(rates)
        self.rates = rates

    def at(self, t: int) -> float:
        d = datetime.fromtimestamp(t / 1000, timezone.utc).date()
        i = bisect_right(self.days, d) - 1
        return self.rates[self.days[max(i, 0)]]


@dataclass
class Sleeve:
    coin: str
    equity: dict[int, float] = field(default_factory=dict)   # capital units, idle interest included
    strategy: dict[int, float] = field(default_factory=dict)  # capital units, strategy P&L only
    trades: list[dict] = field(default_factory=list)
    entries: int = 0
    rebalances: int = 0
    liquidations: int = 0
    deployed_hours: int = 0
    deployed_tbill: float = 0.0  # sum of hourly T-bill accrual over deployed hours (capital units)


def _open(sp: float, mk: float, t: int, stress: float, reason: str) -> dict:
    q = NOTIONAL / sp
    cost = (sp * q * SPOT_FILL + mk * q * PERP_FILL) * stress
    return {"q": q, "spot_in": sp, "perp_in": mk, "entry_t": t, "funding": 0.0, "costs": cost, "reason": reason,
            "liquidated": False}


def _close(sleeve: Sleeve, pos: dict, sp: float, mk: float, t: int, stress: float, why: str) -> float:
    q = pos["q"]
    exit_cost = (sp * q * SPOT_FILL + mk * q * PERP_FILL) * stress
    price_pnl = q * (sp - pos["spot_in"]) + q * (pos["perp_in"] - mk)
    pnl = price_pnl + pos["funding"] - pos["costs"] - exit_cost
    sleeve.trades.append({"coin": sleeve.coin, "entry": _iso(pos["entry_t"]), "exit": _iso(t), "why": why,
                          "opened_by": pos["reason"], "days": round((t - pos["entry_t"]) / DAY, 2),
                          "hours": (t - pos["entry_t"]) // HOUR,
                          "funding": round(pos["funding"], 6), "price_pnl": round(price_pnl, 6),
                          "costs": round(pos["costs"] + exit_cost, 6), "pnl": round(pnl, 6)})
    return pnl


def signals(funding: list[tuple[int, float]], start: int, end: int) -> dict[int, tuple[float, float]]:
    """Next bar open -> (S7, S3), observed at each funding timestamp in [start, end)."""
    out, times = {}, [t for t, _ in funding]
    prefix = [0.0]
    for _, r in funding:
        prefix.append(prefix[-1] + r)
    for i, (t, _) in enumerate(funding):
        if not start <= t < end:
            continue
        s7 = prefix[i + 1] - prefix[bisect_right(times, t - 7 * DAY)]
        s3 = prefix[i + 1] - prefix[bisect_right(times, t - 3 * DAY)]
        out[(t // HOUR + 1) * HOUR] = (s7, s3)
    return out


def simulate(coin: str, spot: Bars, mark: Bars, funding: list[tuple[int, float]], tbill: TbillCurve,
             start: int, end: int, stress: float) -> Sleeve:
    sleeve = Sleeve(coin)
    sig = signals(funding, start, end)
    pay: dict[int, list[tuple[int, float]]] = {}
    for t, r in funding:
        if start <= t < end:
            pay.setdefault((t // HOUR) * HOUR, []).append((t, r))
    pos, realized, interest, rebalance_due = None, 0.0, 0.0, False
    for t in range(start, end, HOUR):
        sp, mk = spot.get(t), mark.get(t)
        if sp is None or mk is None:
            raise ValueError(f"{coin}: no price at {_iso(t)}")
        # 1) funding stamped at this hour pays a position held through the previous hour
        if pos is not None and pos["entry_t"] <= t - HOUR:
            for _, rate in pay.get(t, ()):
                pos["funding"] += rate * pos["q"] * mk[0]
        # 2) actions at this bar's open: rebalance (flagged last bar), then the signal
        if pos is not None and rebalance_due:
            realized += _close(sleeve, pos, sp[0], mk[0], t, stress, "rebalance")
            pos = _open(sp[0], mk[0], t, stress, "rebalance")
            sleeve.rebalances += 1
        rebalance_due = False
        if t in sig:
            s7, s3 = sig[t]
            if pos is None and s7 > ENTRY_S7 and s3 >= EXIT_S3:  # amendment 1: never enter into the exit condition
                pos = _open(sp[0], mk[0], t, stress, "signal")
                sleeve.entries += 1
            elif pos is not None and s3 < EXIT_S3:
                realized += _close(sleeve, pos, sp[0], mk[0], t, stress, "signal_exit")
                pos = None
        # 3) idle cash earns T-bills; deployed capital does not
        hourly_tbill = tbill.at(t) / HOURS_PER_YEAR
        if pos is None:
            interest += hourly_tbill
        else:
            sleeve.deployed_hours += 1
            sleeve.deployed_tbill += hourly_tbill
        # 4) hourly mark, both legs at the close; liquidation on the short's high; rebalance on the short's close
        unreal = 0.0
        if pos is not None:
            if mk[1] > pos["perp_in"] * LIQUIDATION_MULTIPLE and not pos["liquidated"]:
                pos["liquidated"] = True
                sleeve.liquidations += 1
            if mk[3] >= pos["perp_in"] * REBALANCE_MULTIPLE:
                rebalance_due = True
            unreal = pos["q"] * (sp[3] - pos["spot_in"]) + pos["q"] * (pos["perp_in"] - mk[3]) \
                + pos["funding"] - pos["costs"]
        sleeve.strategy[t] = realized + unreal
        sleeve.equity[t] = realized + unreal + interest
    if pos is not None:
        last = end - HOUR
        sp, mk = spot.get(last), mark.get(last)
        realized += _close(sleeve, pos, sp[3], mk[3], last, stress, "period_end")
        sleeve.strategy[last] = realized
        sleeve.equity[last] = realized + interest
    return sleeve


def _curve(sleeves: list[Sleeve], attr: str, start: int, end: int) -> list[float]:
    return [mean(getattr(s, attr)[t] for s in sleeves) for t in range(start, end, HOUR)]


def summarize(sleeves: list[Sleeve], tbill: TbillCurve, start_dt: datetime, end_dt: datetime,
              drop_best: bool = False) -> dict:
    start, end = ms(start_dt), ms(end_dt)
    n = len(sleeves)
    trades = sorted((t for s in sleeves for t in s.trades), key=lambda t: t["pnl"], reverse=True)
    kept = trades[1:] if drop_best and trades else trades
    pnl = sum(t["pnl"] for t in kept)
    hours = sum(t["hours"] for t in kept)
    # T-bill over the deployed hours, as a rate (deployed_tbill is accrual per sleeve, capital 1)
    tbill_deployed_hours = sum(s.deployed_tbill for s in sleeves)
    all_hours = sum(s.deployed_hours for s in sleeves)
    tbill_rate_deployed = (tbill_deployed_hours / all_hours * HOURS_PER_YEAR) if all_hours else None
    ann_deployed = pnl / (hours / HOURS_PER_YEAR) if hours else None
    excess = (ann_deployed - tbill_rate_deployed) if ann_deployed is not None and tbill_rate_deployed is not None else None
    out = {"entries": sum(s.entries for s in sleeves), "round_trips": len(kept),
           "annualized_on_deployed": _r(ann_deployed), "tbill_over_deployed": _r(tbill_rate_deployed),
           "excess_on_deployed": _r(excess), "deployed_share": round(all_hours / (n * (end - start) / HOUR), 4)}
    if drop_best:
        return out
    equity = _curve(sleeves, "equity", start, end)
    strategy = _curve(sleeves, "strategy", start, end)
    tbill_only = sum(tbill.at(t) for t in range(start, end, HOUR)) / HOURS_PER_YEAR
    peak, max_dd = 1.0, 0.0
    for v in equity:
        peak = max(peak, 1 + v)
        max_dd = max(max_dd, (peak - (1 + v)) / peak)
    quarters = []
    bounds = [q for q in quarter_starts(start_dt, end_dt) if start_dt <= q <= end_dt]
    for a, b in zip(bounds, bounds[1:]):
        ia, ib = (ms(a) - start) // HOUR, (ms(b) - start) // HOUR
        e0 = equity[ia - 1] if ia else 0.0
        s0 = strategy[ia - 1] if ia else 0.0
        quarters.append({"quarter": f"{a.year}Q{(a.month - 1) // 3 + 1}", "portfolio": round(equity[ib - 1] - e0, 6),
                         "strategy_only": round(strategy[ib - 1] - s0, 6)})
    out.update({
        "portfolio_return": round(equity[-1], 6), "tbill_only_return": round(tbill_only, 6),
        "years": round(len(equity) / HOURS_PER_YEAR, 3),
        "max_drawdown": round(max_dd, 6), "liquidations": sum(s.liquidations for s in sleeves),
        "rebalances": sum(s.rebalances for s in sleeves),
        "quarters_positive": sum(q["portfolio"] > 0 for q in quarters),
        "quarters_positive_strategy_only": sum(q["strategy_only"] > 0 for q in quarters),
        "quarters_total": len(quarters), "quarters": quarters,
        "per_sleeve": {s.coin: {"entries": s.entries, "strategy_pnl": round(s.strategy[end - HOUR], 6),
                                "deployed_share": round(s.deployed_hours / ((end - start) / HOUR), 4)} for s in sleeves},
        "trade_log": sorted((t for s in sleeves for t in s.trades), key=lambda t: t["entry"]),
    })
    return out


def _r(x: float | None) -> float | None:
    return round(x, 6) if x is not None else None


def evaluate(full: dict, no_best: dict, no_eth: dict) -> dict:
    checks = {
        "1_activity": full["entries"] >= PASS["min_entries"],
        "2_excess_on_deployed": (full["excess_on_deployed"] or -1) >= PASS["min_excess"],
        "3_portfolio_beats_tbills": full["portfolio_return"] > full["tbill_only_return"],
        "4_quarters_positive": full["quarters_positive"] >= PASS["min_quarters_positive"],
        "5_drawdown_and_no_liquidations": full["max_drawdown"] <= PASS["max_drawdown"] and full["liquidations"] == 0,
        "6_without_best_trade": (no_best["excess_on_deployed"] or -1) >= PASS["min_excess"],
        "7_without_eth": (no_eth["excess_on_deployed"] or -1) >= PASS["min_excess"]
        and no_eth["portfolio_return"] > no_eth["tbill_only_return"],
    }
    return {"checks": checks, "pass": all(checks.values())}


def run(period: str, data: Path = DATA) -> dict:
    start_dt, end_dt = PERIODS[period]
    start, end = ms(start_dt), ms(end_dt)
    tbill = TbillCurve(load_tbill(data / "treasury"))
    inputs = {c: (load_bars(data / f"binance/spot/klines_1h/{c}USDT"),
                  load_bars(data / f"binance/um/markPriceKlines_1h/{c}USDT"),
                  load_hl_funding(data / f"hyperliquid/fundingHistory/{c}.json")) for c in COINS}
    out = {"period": period, "start": start_dt.isoformat(), "end": end_dt.isoformat(),
           "costs": {"base_round_trip": BASE_ROUND_TRIP, "stress": STRESS}}
    for stress, label in ((1.0, "base_1x"), (STRESS, "stress_2x")):
        sleeves = {c: simulate(c, *inputs[c], tbill, start, end, stress) for c in COINS}
        full = summarize(list(sleeves.values()), tbill, start_dt, end_dt)
        no_best = summarize(list(sleeves.values()), tbill, start_dt, end_dt, drop_best=True)
        no_eth = summarize([sleeves["BTC"], sleeves["SOL"]], tbill, start_dt, end_dt)
        no_eth.pop("trade_log")
        res = {"portfolio": full, "without_best_trade": no_best, "without_eth": no_eth}
        if stress == STRESS:
            res["decision"] = evaluate(full, no_best, no_eth)
        out[label] = res
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=sorted(PERIODS), required=True)
    args = ap.parse_args()
    result = run(args.period)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"hyperliquid_funding_carry_v1_{args.period}.json"
    path.write_text(json.dumps(result, indent=1))
    s = result["stress_2x"]
    print(json.dumps({"period": args.period, "decision": s.get("decision"),
                      "portfolio": {k: v for k, v in s["portfolio"].items() if k not in ("trade_log", "quarters")},
                      "without_best_trade": s["without_best_trade"],
                      "without_eth": {k: v for k, v in s["without_eth"].items() if k != "quarters"}}, indent=1))
    print("written", path)


if __name__ == "__main__":
    main()
