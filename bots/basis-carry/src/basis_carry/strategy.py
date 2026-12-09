"""Pure rule logic for basis carry v1 (inverse venue). Mirrors ops/research/basis_carry_v1.py exactly."""
from __future__ import annotations

from dataclasses import dataclass

DAY_MS = 86_400_000
COST_RT = 0.003
STRESS = 2.0
CAPITAL_MULTIPLE = 1.0          # inverse venue, coin collateral
RISK_PREMIUM = 0.03
MIN_DAYS, EARLY_EXIT_MIN_DAYS = 30, 7
LISTING_SKIP_MS = DAY_MS        # amendment 1
SLOT_FRACTION, MAX_OPEN = 0.25, 4

# Ladder limits (paper-to-live-ladder.md §3)
LOSS_CAP_FRACTION = 0.25
DAILY_STOP_FRACTION = 0.05
MAX_DATA_AGE_MS = 120_000


def net_annualized(basis: float, days: float, cost: float) -> float:
    return (basis - cost) * 365 / days / CAPITAL_MULTIPLE


@dataclass
class Candidate:
    name: str
    currency: str
    days: float
    basis: float
    net: float
    index: float
    bid: float
    contract_size: float


def entry_candidates(instruments: list[dict], tickers: dict[str, dict], now_ms: int, tbill: float,
                     held: set[str]) -> list[Candidate]:
    hurdle = tbill + RISK_PREMIUM
    out = []
    for inst in instruments:
        name = inst["instrument_name"]
        tk = tickers.get(name)
        days = (inst["expiration_timestamp"] - now_ms) / DAY_MS
        if (name in held or not tk or days < MIN_DAYS or now_ms < inst["creation_timestamp"] + LISTING_SKIP_MS
                or not tk.get("index_price") or not tk.get("mark_price") or not tk.get("best_bid_price")):
            continue
        basis = tk["mark_price"] / tk["index_price"] - 1
        net = net_annualized(basis, days, COST_RT * STRESS)
        if net >= hurdle:
            out.append(Candidate(name, inst["base_currency"], days, basis, net, tk["index_price"],
                                 tk["best_bid_price"], inst["contract_size"]))
    return sorted(out, key=lambda c: -c.net)


def should_exit_early(mark: float, index: float, days_left: float, tbill: float) -> bool:
    if days_left <= EARLY_EXIT_MIN_DAYS or index <= 0:
        return False
    return net_annualized(mark / index - 1, days_left, COST_RT * STRESS / 2) < tbill


def short_face_usd(slot_usd: float, index: float, fut_price: float, contract_size: float) -> tuple[float, float]:
    """Coin quantity for the slot and the inverse-future USD face that hedges it, rounded to whole contracts."""
    coin = slot_usd / CAPITAL_MULTIPLE / index
    face = max(contract_size, round(coin * fut_price / contract_size) * contract_size)
    return coin, face


SPOT_SLIPPAGE_CAP = 0.002  # IOC spot buy limit: best ask + 0.2%


def position_pnl_usd(coin: float, spot0: float, face: float, fut0: float, spot: float, fut: float) -> float:
    """Coin held plus a short inverse future of USD face `face`, valued in USD at `spot`, before fees.

    With face = coin * fut0 this equals coin * spot * fut0 / fut - coin * spot0 (the locked basis at convergence).
    """
    return coin * (spot - spot0) + face * (1 / fut - 1 / fut0) * spot


def data_is_fresh(ticker_ms: int, now_ms: int) -> bool:
    return 0 <= now_ms - ticker_ms <= MAX_DATA_AGE_MS
