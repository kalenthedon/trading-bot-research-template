"""Basis carry v1 (rules: basis-carry-v1-registration.md).

    python3 -m research.basis_carry_v1 --period design    # Binance, code check only
    python3 -m research.basis_carry_v1 --period holdout   # Deribit, scored once
"""
from __future__ import annotations

import argparse
import gzip
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HOUR, DAY = 3_600_000, 86_400_000
COST_RT = 0.003
RISK_PREMIUM = 0.03
MIN_DAYS, EARLY_EXIT_MIN_DAYS = 30, 7
LISTING_SKIP_MS = 24 * 3_600_000  # amendment 1: listing-hour opens are auction artefacts
SLOT, MAX_OPEN = 0.25, 4
LIQ_MULT = 1.45
CAPITAL_MULTIPLE = {"inverse": 1.0, "linear": 1.5}
START, END = datetime(2021, 1, 1, tzinfo=timezone.utc), datetime(2026, 10, 31, tzinfo=timezone.utc)
HOLDOUT_DIR = Path(__file__).resolve().parents[1] / "data/basis-carry-v1/deribit"


@dataclass
class Contract:
    name: str
    asset: str
    expiry_ms: int
    o: dict[int, float]
    h: dict[int, float]
    c: dict[int, float]
    first_ms: int = 0

    def __post_init__(self) -> None:
        if not self.first_ms and self.o:
            self.first_ms = min(self.o)


@dataclass
class Spot:
    o: dict[int, float]
    c: dict[int, float]


@dataclass
class Book:
    venue: str
    stress: float
    cash: float = 1.0
    tbill_only: float = 1.0
    open: list[dict] = field(default_factory=list)
    trades: list[dict] = field(default_factory=list)

    @property
    def cm(self) -> float:
        return CAPITAL_MULTIPLE[self.venue]

    def side_cost(self) -> float:
        return COST_RT * self.stress / 2


def rate_on(tbill: dict[date, float], day: date) -> float | None:
    return next((tbill[d] for d in (day - timedelta(days=k) for k in range(10)) if d in tbill), None)


def net_annualized(basis: float, days: float, cost: float, cm: float) -> float:
    return (basis - cost) * 365 / days / cm


def _value(book: Book, pos: dict, spot_px: float, fut_px: float) -> float:
    """USD P&L of a position if closed at these prices, before exit costs."""
    q, s0, f0 = pos["qty"], pos["spot0"], pos["fut0"]
    if book.venue == "linear":
        return q * (spot_px - s0) + q * (f0 - fut_px)
    # inverse: q coins held, short USD face q*f0; value q*spot*f0/fut
    return q * spot_px * f0 / fut_px - q * s0


def _close(book: Book, pos: dict, t: int, spot_px: float, fut_px: float, reason: str, exit_mult: float = 1.0) -> None:
    pnl = _value(book, pos, spot_px, fut_px) - pos["entry_cost"] - book.side_cost() * exit_mult * pos["qty"] * spot_px
    days = (t - pos["t0"]) / DAY
    book.cash += SLOT + pnl
    book.open.remove(pos)
    book.trades.append({"contract": pos["name"], "entry": _iso(pos["t0"]), "exit": _iso(t), "reason": reason,
                        "days": round(days, 2), "entry_basis": round(pos["basis"], 6), "entry_net": round(pos["net"], 6),
                        "pnl": pnl, "tbill_on_capital": pos["tbill_accrued"]})


def _iso(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%d")


def simulate(contracts: list[Contract], spots: dict[str, Spot], tbill: dict[date, float], venue: str,
             start: datetime = START, end: datetime = END, stress: float = 2.0) -> Book:
    book = Book(venue, stress)
    day = start.date()
    last_t = None
    while day <= end.date():
        t = int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp() * 1000) + 8 * HOUR
        rate = rate_on(tbill, day)
        day += timedelta(days=1)
        if rate is None:
            continue
        if last_t is not None:
            elapsed = (t - last_t) / DAY
            book.cash += book.cash * rate / 365 * elapsed
            book.tbill_only += book.tbill_only * rate / 365 * elapsed
            for pos in book.open:
                pos["tbill_accrued"] += SLOT * rate / 365 * elapsed
        # liquidation scan over the hours since the last check (linear only)
        if venue == "linear" and last_t is not None:
            for pos in list(book.open):
                ct = pos["contract"]
                for th in range(last_t + HOUR, t + 1, HOUR):
                    if ct.h.get(th, 0) >= pos["fut0"] * LIQ_MULT:
                        sp = spots[ct.asset].c.get(th) or spots[ct.asset].o.get(t)
                        _close(book, pos, th, sp, pos["fut0"] * LIQ_MULT, "liquidated", exit_mult=2.0)
                        break
        last_t = t
        # settlements and early exits
        for pos in list(book.open):
            ct = pos["contract"]
            sp = spots[ct.asset].o.get(t)
            if ct.expiry_ms <= t:
                settle = spots[ct.asset].o.get(ct.expiry_ms) or sp
                _close(book, pos, t, settle, settle, "expiry")
                continue
            days_left = (ct.expiry_ms - t) / DAY
            fut = ct.o.get(t)
            if sp and fut and days_left > EARLY_EXIT_MIN_DAYS:
                remaining = net_annualized(fut / sp - 1, days_left, book.side_cost(), book.cm)
                if remaining < rate:
                    _close(book, pos, t, sp, fut, "early_exit")
        # entries
        hurdle = rate + RISK_PREMIUM
        held = {p["name"] for p in book.open}
        cands = []
        for ct in contracts:
            days = (ct.expiry_ms - t) / DAY
            sp, fut = spots[ct.asset].o.get(t), ct.o.get(t)
            if ct.name in held or days < MIN_DAYS or not sp or not fut or t < ct.first_ms + LISTING_SKIP_MS:
                continue
            basis = fut / sp - 1
            net = net_annualized(basis, days, COST_RT * stress, book.cm)
            if net >= hurdle:
                cands.append((net, basis, ct, sp, fut))
        for net, basis, ct, sp, fut in sorted(cands, key=lambda x: -x[0]):
            if len(book.open) >= MAX_OPEN or book.cash < SLOT - 1e-12:
                break
            qty = SLOT / book.cm / sp
            book.cash -= SLOT
            book.open.append({"name": ct.name, "contract": ct, "t0": t, "qty": qty, "spot0": sp, "fut0": fut,
                              "basis": basis, "net": net, "entry_cost": book.side_cost() * qty * sp, "tbill_accrued": 0.0})
    # anything still open at the end is marked at the last opens (information; holdout ends before late expiries)
    for pos in list(book.open):
        ct = pos["contract"]
        sp = spots[ct.asset].o.get(last_t) or pos["spot0"]
        _close(book, pos, last_t, sp, ct.o.get(last_t) or sp, "period_end")
    return book


def evaluate(book: Book) -> dict:
    trades = book.trades
    cap_years = sum(SLOT * tr["days"] / 365 for tr in trades)

    def excess(rows: list[dict]) -> float | None:
        cy = sum(SLOT * r["days"] / 365 for r in rows)
        return (sum(r["pnl"] for r in rows) - sum(r["tbill_on_capital"] for r in rows)) / cy if cy else None

    best = max(trades, key=lambda r: r["pnl"]) if trades else None
    ex = excess(trades)
    ex_best = excess([r for r in trades if r is not best]) if best else None
    reasons: dict[str, int] = {}
    for r in trades:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    worst = min((r["pnl"] for r in trades), default=0.0)
    rules = {
        "1_entries_ge_10": len(trades) >= 10,
        "2_excess_on_deployed_ge_3pct": ex is not None and ex >= RISK_PREMIUM,
        "3_portfolio_beats_tbill": book.cash > book.tbill_only,
        "4_no_liquidation_worst_ge_minus_2pct": reasons.get("liquidated", 0) == 0 and worst >= -0.02,
        "5_excess_ex_best_ge_3pct": ex_best is not None and ex_best >= RISK_PREMIUM,
    }
    years: dict[str, float] = {}
    for r in trades:
        years[r["entry"][:4]] = years.get(r["entry"][:4], 0.0) + r["pnl"]
    return {"entries": len(trades), "capital_years_deployed": round(cap_years, 4),
            "excess_on_deployed": ex, "excess_ex_best": ex_best,
            "portfolio_end": book.cash, "tbill_only_end": book.tbill_only, "worst_trade_pnl": worst,
            "exit_reasons": reasons, "pnl_by_entry_year": years, "rules": rules, "pass": all(rules.values()),
            "trades": [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()} for r in trades]}


# ---------------------------------------------------------------- data
def _spots() -> dict[str, Spot]:
    from research.fast_iter_carry_v1 import DATA, load_bars
    out = {}
    for a in ("BTC", "ETH"):
        b = load_bars(DATA / f"binance/spot/klines_1h/{a}USDT")
        out[a] = Spot(b.o, b.c)
    return out


def binance_contracts() -> list[Contract]:
    from research.fast_iter_carry_v1 import DATA, load_bars, quarterly_contracts
    out = []
    for a in ("BTC", "ETH"):
        for name, exp in quarterly_contracts(f"{a}USDT"):
            b = load_bars(DATA / "binance/um/klines_1h" / name)
            exp_ms = int(datetime.combine(exp, datetime.min.time(), timezone.utc).timestamp() * 1000) + 8 * HOUR
            out.append(Contract(name, a, exp_ms, b.o, b.h, b.c))
    return out


def deribit_contracts(root: Path = HOLDOUT_DIR) -> list[Contract]:
    out = []
    for p in sorted(root.glob("*.json.gz")):
        with gzip.open(p, "rt") as fh:
            d = json.load(fh)
        bars = {int(k): v for k, v in d["bars"].items()}
        out.append(Contract(d["instrument"], d["currency"], d["expiration_ms"],
                            {k: v[0] for k, v in bars.items()}, {k: v[1] for k, v in bars.items()},
                            {k: v[3] for k, v in bars.items()}))
    return out


def run(period: str) -> dict:
    from research.fast_iter_carry_v1 import DATA, load_tbill
    tbill = load_tbill(DATA / "treasury")
    venue, contracts = ("linear", binance_contracts()) if period == "design" else ("inverse", deribit_contracts())
    spots = _spots()
    out = {"period": period, "venue": venue, "contracts": len(contracts),
           "stress_2x": evaluate(simulate(contracts, spots, tbill, venue, stress=2.0)),
           "base_1x_info": evaluate(simulate(contracts, spots, tbill, venue, stress=1.0))}
    out["base_1x_info"].pop("trades")
    out["pass"] = out["stress_2x"]["pass"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=["design", "holdout"], required=True)
    period = ap.parse_args().period
    res = run(period)
    path = Path(__file__).parent / "results" / f"basis_carry_v1_{period}.json"
    path.write_text(json.dumps(res, indent=1))
    s = res["stress_2x"]
    print(json.dumps({k: v for k, v in s.items() if k != "trades"}, indent=1))


if __name__ == "__main__":
    main()
