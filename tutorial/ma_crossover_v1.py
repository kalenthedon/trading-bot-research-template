"""BTC moving-average crossover v1: the tutorial backtest. Implements `studies/ma-crossover-v1-registration.md`.

Read this file top to bottom: loading, the daily loop, the metrics, then the pass rules.

    python3 -m tutorial.ma_crossover_v1 --period design    # code check only; rules are fixed
    python3 -m tutorial.ma_crossover_v1 --period holdout   # scored ONCE
"""
from __future__ import annotations

import argparse
import csv
import json
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "tutorial"
RESULTS = Path(__file__).resolve().parent / "results"

# ---- the registered rules (never change these after registering)
FAST, SLOW = 20, 100
COST_PER_SIDE = 0.0015  # 0.10% fee + 0.05% slippage
STRESS = 2.0            # decisions use 2x costs
PERIODS = {"design": (date(2018, 1, 1), date(2021, 12, 31)), "holdout": (date(2022, 1, 1), date(2025, 12, 31))}
HALVES = (date(2024, 1, 1),)  # the holdout is split here for rule 5
PASS = {"min_round_trips": 8, "margin_over_tbill": 0.03, "max_drawdown": 0.25}


@dataclass
class Day:
    day: date
    open: float
    close: float


# ---------------------------------------------------------------- loading
def load_prices(path: Path = DATA / "btcusdt_1d.csv") -> list[Day]:
    with path.open() as f:
        return [Day(date.fromisoformat(r["date"]), float(r["open"]), float(r["close"])) for r in csv.DictReader(f)]


class Tbill:
    """The latest published T-bill rate on or before a date (weekends and holidays carry the last rate forward)."""

    def __init__(self, rates: dict[date, float]):
        self.days = sorted(rates)
        self.rates = rates

    def on(self, d: date) -> float:
        i = bisect_right(self.days, d) - 1
        return self.rates[self.days[max(i, 0)]]


def load_tbill(path: Path = DATA / "tbill_13w.csv") -> Tbill:
    with path.open() as f:
        return Tbill({date.fromisoformat(r["date"]): float(r["rate"]) for r in csv.DictReader(f)})


# ---------------------------------------------------------------- the backtest
def backtest(prices: list[Day], tbill: Tbill, start: date, end: date, stress: float = STRESS) -> dict:
    cost = COST_PER_SIDE * stress
    closes = [p.close for p in prices]
    equity, coins, want_long = 1.0, 0.0, False  # start in cash; equity is the cash value when flat
    trades, curve, entry_value, entry_day, last_close = [], [], 0.0, None, 0.0
    for i, p in enumerate(prices):
        if p.day < start or p.day > end:
            continue
        last_close = p.close
        # 1) yesterday's signal is filled at today's OPEN (no peeking at today's close)
        if want_long and coins == 0.0:
            entry_value, entry_day = equity, p.day
            coins = equity * (1 - cost) / p.open
        elif not want_long and coins > 0.0:
            equity = coins * p.open * (1 - cost)
            trades.append({"entry": entry_day.isoformat(), "exit": p.day.isoformat(),
                           "return": round(equity / entry_value - 1, 6)})
            coins = 0.0
        # 2) cash earns one day of T-bill interest
        if coins == 0.0:
            equity *= 1 + tbill.on(p.day) / 365
        # 3) mark equity at today's close
        curve.append((p.day, coins * p.close if coins else equity))
        # 4) today's close decides tomorrow's position (needs SLOW days of history)
        if i + 1 >= SLOW:
            fast = sum(closes[i + 1 - FAST:i + 1]) / FAST
            slow = sum(closes[i + 1 - SLOW:i + 1]) / SLOW
            want_long = fast > slow
    if coins > 0.0:  # period end: sell at the last close
        last = curve[-1][0]
        equity = coins * last_close * (1 - cost)
        trades.append({"entry": entry_day.isoformat(), "exit": last.isoformat(), "return": round(equity / entry_value - 1, 6),
                       "closed_at_period_end": True})
        curve[-1] = (last, equity)
    return {"curve": curve, "trades": trades}


# ---------------------------------------------------------------- metrics
def annualized(growth: float, days: int) -> float:
    return growth ** (365 / days) - 1 if days > 0 and growth > 0 else -1.0


def tbill_growth(tbill: Tbill, start: date, end: date, curve_days: list[date]) -> float:
    g = 1.0
    for d in curve_days:
        if start <= d <= end:
            g *= 1 + tbill.on(d) / 365
    return g


def max_drawdown(values: list[float]) -> float:
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = max(worst, 1 - v / peak)
    return worst


def summarize(result: dict, tbill: Tbill, start: date, end: date) -> dict:
    curve, trades = result["curve"], result["trades"]
    days = [d for d, _ in curve]
    values = [v for _, v in curve]
    n_days = (days[-1] - days[0]).days + 1
    final = values[-1]
    tbill_rate = annualized(tbill_growth(tbill, start, end, days), n_days)
    best = max((t["return"] for t in trades), default=0.0)
    halves = []
    bounds = [start, *HALVES, end + timedelta(days=1)]
    for a, b in zip(bounds, bounds[1:]):
        idx = [k for k, d in enumerate(days) if a <= d < b]
        if not idx:
            continue
        before = values[idx[0] - 1] if idx[0] > 0 else 1.0
        halves.append({"from": a.isoformat(), "to": days[idx[-1]].isoformat(),
                       "strategy_growth": round(values[idx[-1]] / before, 6),
                       "tbill_growth": round(tbill_growth(tbill, a, days[idx[-1]], days), 6)})
    return {
        "round_trips": len(trades),
        "final_equity": round(final, 6),
        "annualized_return": round(annualized(final, n_days), 6),
        "tbill_annualized": round(tbill_rate, 6),
        "max_drawdown": round(max_drawdown(values), 6),
        "annualized_without_best_trade": round(annualized(final / (1 + best), n_days), 6) if trades else None,
        "share_of_days_in_btc": round(_share_long(curve, trades), 4),
        "halves": halves,
        "trades": trades,
    }


def _share_long(curve: list, trades: list[dict]) -> float:
    held = sum((date.fromisoformat(t["exit"]) - date.fromisoformat(t["entry"])).days for t in trades)
    return held / max(1, (curve[-1][0] - curve[0][0]).days)


def evaluate(s: dict) -> dict:
    hurdle = s["tbill_annualized"] + PASS["margin_over_tbill"]
    checks = {
        "1_activity": s["round_trips"] >= PASS["min_round_trips"],
        "2_beats_tbill_plus_3pct": s["annualized_return"] >= hurdle,
        "3_max_drawdown": s["max_drawdown"] <= PASS["max_drawdown"],
        "4_without_best_trade": s["annualized_without_best_trade"] is not None
        and s["annualized_without_best_trade"] >= hurdle,
        "5_both_halves_beat_tbills": bool(s["halves"]) and all(h["strategy_growth"] > h["tbill_growth"] for h in s["halves"]),
    }
    return {"hurdle": round(hurdle, 6), "checks": checks, "pass": all(checks.values())}


def run(period: str) -> dict:
    start, end = PERIODS[period]
    prices, tbill = load_prices(), load_tbill()
    out = {"period": period, "start": start.isoformat(), "end": end.isoformat()}
    for stress, label in ((1.0, "base_1x"), (STRESS, "stress_2x")):
        s = summarize(backtest(prices, tbill, start, end, stress), tbill, start, end)
        if stress == STRESS:
            s["decision"] = evaluate(s)
        out[label] = s
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=sorted(PERIODS), required=True)
    result = run(ap.parse_args().period)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"ma_crossover_v1_{result['period']}.json"
    path.write_text(json.dumps(result, indent=1))
    s = result["stress_2x"]
    print(json.dumps({k: v for k, v in s.items() if k != "trades"}, indent=1))
    print("written", path)


if __name__ == "__main__":
    main()
