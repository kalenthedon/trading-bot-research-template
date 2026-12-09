"""Basis carry v1, ladder rung 1: Deribit testnet runner.

    cd bots/basis-carry
    PYTHONPATH=src:../.. python3 -m basis_carry.runner cycle      # one cycle (systemd timer: every 15 min)
    PYTHONPATH=src:../.. python3 -m basis_carry.runner signal     # public data only: what would the rule do now?
    PYTHONPATH=src:../.. python3 -m basis_carry.runner drill      # mechanics: buy coin + 1-contract short, kill, verify flat
    PYTHONPATH=src:../.. python3 -m basis_carry.runner kill       # cancel and flatten everything, then halt
    PYTHONPATH=src:../.. python3 -m basis_carry.runner resume     # clear a halt after a written review

Both legs are real testnet orders: the coin is bought on Deribit spot (BTC_USDC / ETH_USDC) and the inverse future is
sold against what filled. Set BASIS_CARRY_SPOT_LEG=virtual to mark the coin at the index instead. Testnet spot books are
thin and off-index, so testnet P&L is a mechanics check, not evidence. Credentials come only from the environment
(DERIBIT_CLIENT_ID, DERIBIT_CLIENT_SECRET) and are never logged.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

from basis_carry import strategy as S
from basis_carry.deribit import Client, DeribitError

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "deployment"
CAPITAL_USD = 500.0          # rung-2 two-leg figure; rung 1 mirrors it on testnet
CURRENCIES = ("BTC", "ETH")
DECISION_HOUR_UTC = 8
KILL_DEADLINE_S = 60
SPOT_LEG = os.environ.get("BASIS_CARRY_SPOT_LEG", "real")


# ---------------------------------------------------------------- state
def _now_ms() -> int:
    return int(time.time() * 1000)


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, root: Path = STATE_DIR):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "state.json"
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            "positions": [], "realized_usd": 0.0, "halted": None, "day": None, "day_start_pnl": 0.0,
            "last_decision_day": None, "tbill": None, "round_trips": 0, "drills": 0, "started_at": None}

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.path)

    def log(self, kind: str, row: dict) -> None:
        with (self.root / f"{kind}.jsonl").open("a") as fh:
            fh.write(json.dumps(row) + "\n")

    @property
    def kill_flag(self) -> Path:
        return self.root / "KILL"


# ---------------------------------------------------------------- execution helpers
def _fill(order_result: dict, index: float) -> tuple[float, float, float]:
    """(filled amount, average price, fee in USD) from a Deribit buy/sell result.

    Futures fees are charged in the coin; spot fees may be in the coin or in USDC.
    """
    order = order_result.get("order", {})
    fee_usd = 0.0
    for t in order_result.get("trades", []):
        fee = float(t.get("fee") or 0)
        fee_usd += fee if str(t.get("fee_currency", "")).upper() in ("USDC", "USDT", "USD") else fee * index
    return float(order.get("filled_amount") or 0), float(order.get("average_price") or 0), fee_usd


def _virtual_spot_cost(notional_usd: float) -> float:
    """Modelled spot-leg cost per side: half of the base 0.30% round trip is the two legs' share; spot takes half."""
    return notional_usd * S.COST_RT / 2 / 2


def _spot_buy(client: Client, store: Store, currency: str, coin: float, now_ms: int, label: str) -> tuple[float, float, float]:
    """Buy coin on spot (IOC, capped at best ask + 0.2%). Returns (coin filled, average price, fee USD)."""
    tk = client.spot_ticker(currency)
    limit = round(tk["best_ask_price"] * (1 + S.SPOT_SLIPPAGE_CAP), 2)
    res = client.spot_buy(f"{currency}_USDC", round(coin, 8), limit, f"bc1-{label}-spot"[:64])
    filled, avg, fee = _fill(res, tk["index_price"])
    store.log("fills", {"at": _iso(now_ms), "side": "buy", "instrument": f"{currency}_USDC", "coin": filled,
                        "price": avg, "fee_usd": fee, "order_id": res.get("order", {}).get("order_id")})
    return filled, avg, fee


def _spot_sell(client: Client, store: Store, currency: str, coin: float, now_ms: int, reason: str) -> tuple[float, float]:
    """Sell coin at market. Returns (average price, fee USD)."""
    index = client.spot_ticker(currency)["index_price"]
    res = client.spot_sell(f"{currency}_USDC", round(coin, 8), f"bc1-{reason}-spot"[:64])
    filled, avg, fee = _fill(res, index)
    store.log("fills", {"at": _iso(now_ms), "side": "sell", "instrument": f"{currency}_USDC", "coin": filled,
                        "price": avg, "fee_usd": fee, "order_id": res.get("order", {}).get("order_id"), "reason": reason})
    if filled + 1e-8 < round(coin, 8):
        raise DeribitError(f"spot sell of {currency} filled {filled} of {coin}")
    return avg, fee


def open_position(client: Client, store: Store, c: S.Candidate, slot_usd: float, now_ms: int, label: str) -> dict | None:
    coin, face = S.short_face_usd(slot_usd, c.index, c.bid, c.contract_size)
    spot0, fees = c.index, 0.0
    if SPOT_LEG == "real":
        coin, spot0, fees = _spot_buy(client, store, c.currency, coin, now_ms, label)
        face = round(coin * c.bid / c.contract_size) * c.contract_size
        if face < c.contract_size:
            if coin > 0:
                _spot_sell(client, store, c.currency, coin, now_ms, "unwind")
            store.log("events", {"at": _iso(now_ms), "event": "entry_spot_too_small", "instrument": c.name, "coin": coin})
            return None
    res = client.sell(c.name, face, c.bid, f"bc1-{label}-{c.name}"[:64])
    filled, avg, fee_usd = _fill(res, c.index)
    if filled <= 0:
        if SPOT_LEG == "real":
            _spot_sell(client, store, c.currency, coin, now_ms, "unwind")
        store.log("events", {"at": _iso(now_ms), "event": "entry_not_filled", "instrument": c.name, "face": face})
        return None
    if SPOT_LEG != "real":
        coin = filled / avg  # hedge exactly what filled
        fees = _virtual_spot_cost(coin * c.index)
    pos = {"instrument": c.name, "currency": c.currency, "face": filled, "coin": coin, "fut0": avg, "spot0": spot0,
           "spot_leg": SPOT_LEG, "opened_at": _iso(now_ms), "entry_net": c.net, "entry_basis": c.basis, "label": label,
           "expiry_ms": now_ms + int(c.days * S.DAY_MS), "fees_usd": fee_usd + fees}
    store.state["positions"].append(pos)
    store.log("fills", {"at": _iso(now_ms), "side": "sell", "instrument": c.name, "face": filled, "price": avg,
                        "fee_usd": fee_usd, "order_id": res.get("order", {}).get("order_id")})
    return pos


def close_position(client: Client, store: Store, pos: dict, now_ms: int, reason: str, index: float,
                   settle_price: float | None = None) -> float:
    if settle_price is None:
        res = client.buy_to_close(pos["instrument"], pos["face"], f"bc1-close-{pos['instrument']}"[:64])
        filled, fut, fee_usd = _fill(res, index)
        store.log("fills", {"at": _iso(now_ms), "side": "buy", "instrument": pos["instrument"], "face": filled,
                            "price": fut, "fee_usd": fee_usd, "order_id": res.get("order", {}).get("order_id"),
                            "reason": reason})
        if filled + 1e-9 < pos["face"]:
            raise DeribitError(f"close of {pos['instrument']} filled {filled} of {pos['face']}")
    else:
        fut, fee_usd, index = settle_price, 0.0, settle_price
    if pos.get("spot_leg", "virtual") == "real":
        spot, spot_fee = _spot_sell(client, store, pos["currency"], pos["coin"], now_ms, reason)
    else:
        spot, spot_fee = index, _virtual_spot_cost(pos["coin"] * index)
    pnl = S.position_pnl_usd(pos["coin"], pos["spot0"], pos["face"], pos["fut0"], spot, fut) - pos["fees_usd"] - fee_usd - spot_fee
    store.state["positions"].remove(pos)
    store.state["realized_usd"] += pnl
    if pos.get("label") != "drill":
        store.state["round_trips"] += 1
    store.log("trades", {"instrument": pos["instrument"], "opened_at": pos["opened_at"], "closed_at": _iso(now_ms),
                         "reason": reason, "label": pos.get("label"), "spot_leg": pos.get("spot_leg"),
                         "entry_net": pos["entry_net"], "pnl_usd": pnl, "fees_usd": pos["fees_usd"] + fee_usd + spot_fee})
    return pnl


def kill(client: Client, store: Store, reason: str, halt: bool = True) -> dict:
    """Cancel every order and flatten every futures position, then verify flat within the deadline."""
    t0 = time.time()
    now = _now_ms()
    errors = []
    try:
        client.cancel_all()
    except DeribitError as exc:
        errors.append(str(exc))
    for pos in list(store.state["positions"]):
        try:
            close_position(client, store, pos, now, reason, client.ticker(pos["instrument"])["index_price"])
        except DeribitError as exc:
            errors.append(str(exc))
    # anything on the exchange that the state does not know about is closed too (dedicated testnet account)
    for cur in CURRENCIES:
        try:
            for p in client.positions(cur):
                if p.get("direction") == "sell":
                    client.buy_to_close(p["instrument_name"], abs(p["size"]), "bc1-kill-orphan")
        except DeribitError as exc:
            errors.append(str(exc))
    flat = False
    while time.time() - t0 < KILL_DEADLINE_S:
        try:
            if not any(client.positions(cur) for cur in CURRENCIES):
                flat = True
                break
        except DeribitError as exc:
            errors.append(str(exc))
        time.sleep(1)
    result = {"at": _iso(now), "reason": reason, "flat": flat, "seconds": round(time.time() - t0, 2), "errors": errors}
    store.log("events", {"event": "kill", **result})
    if halt:
        store.state["halted"] = {"reason": reason, "at": _iso(now)}
    store.save()
    return result


# ---------------------------------------------------------------- one cycle
TBILL_MAX_CACHE_DAYS = 7


def _tbill(store: Store, today: str, warnings: list | None = None) -> float:
    """Today's T-bill rate. If the Treasury fetch fails, reuse the last rate for up to 7 days (T-bill rates move
    slowly) and add a warning, so one source outage does not stop reconciliation, exits and the kill switch."""
    cached = store.state.get("tbill")
    if cached and cached.get("day") == today:
        return cached["rate"]
    from research.basis_scanner_v1 import latest_tbill
    try:
        _, rate = latest_tbill(datetime.now(timezone.utc).date())
    except Exception as exc:
        age = (date.fromisoformat(today) - date.fromisoformat(cached["day"])).days if cached else None
        if age is None or age > TBILL_MAX_CACHE_DAYS:
            raise
        if warnings is not None:
            warnings.append({"tbill_fetch_failed": str(exc)[:200], "using_cached_from": cached["day"]})
        return cached["rate"]
    store.state["tbill"] = {"day": today, "rate": rate}
    return rate


def cycle(client: Client, store: Store, now_ms: int | None = None, tbill: float | None = None,
          capital_usd: float = CAPITAL_USD) -> dict:
    now_ms = now_ms or _now_ms()
    st = store.state
    st["started_at"] = st.get("started_at") or _iso(now_ms)
    today = _iso(now_ms)[:10]
    status: dict = {"generated_at": _iso(now_ms), "rung": 1, "venue": "deribit_testnet", "capital_usd": capital_usd,
                    "actions": [], "warnings": []}

    if store.kill_flag.exists() and not st.get("halted"):
        status["actions"].append({"kill": kill(client, store, "kill_flag")})
    if st.get("halted"):
        status.update(state="halted", halted=st["halted"])
        return _finish(store, status, unrealized=0.0)

    # reconcile state against the exchange
    exchange = {p["instrument_name"]: abs(p["size"]) for cur in CURRENCIES for p in client.positions(cur)}
    ours = {p["instrument"]: p["face"] for p in st["positions"] if p["expiry_ms"] > now_ms}
    if exchange != ours:
        status["warnings"].append({"unreconciled": {"exchange": exchange, "state": ours}})
        status["actions"].append({"kill": kill(client, store, "unreconciled_positions")})
        status.update(state="halted", halted=st["halted"])
        return _finish(store, status, unrealized=0.0)

    rate = tbill if tbill is not None else _tbill(store, today, status["warnings"])
    # mark, settle expired positions, check freshness
    unrealized, stale = 0.0, False
    for pos in list(st["positions"]):
        if pos["expiry_ms"] <= now_ms:
            delivery = client.public("get_delivery_prices", index_name=f"{pos['currency'].lower()}_usd", count=3)
            price = float(delivery["data"][0]["delivery_price"])
            close_position(client, store, pos, now_ms, "expiry", price, settle_price=price)
            continue
        tk = client.ticker(pos["instrument"])
        if not S.data_is_fresh(int(tk["timestamp"]), now_ms):
            stale = True
        pos["mark"], pos["index"] = tk["mark_price"], tk["index_price"]
        unrealized += S.position_pnl_usd(pos["coin"], pos["spot0"], pos["face"], pos["fut0"], tk["index_price"],
                                         tk["mark_price"]) - pos["fees_usd"]

    total = st["realized_usd"] + unrealized
    if st.get("day") != today:
        st["day"], st["day_start_pnl"] = today, total
    if total <= -S.LOSS_CAP_FRACTION * capital_usd:
        status["actions"].append({"kill": kill(client, store, "loss_cap")})
        status.update(state="halted", halted=st["halted"])
        return _finish(store, status, unrealized)
    entries_blocked = total - st["day_start_pnl"] <= -S.DAILY_STOP_FRACTION * capital_usd
    if entries_blocked:
        status["warnings"].append("daily_loss_stop")
    if stale:
        status["warnings"].append("stale_data")

    hour = datetime.fromtimestamp(now_ms / 1000, timezone.utc).hour
    if hour == DECISION_HOUR_UTC and st.get("last_decision_day") != today and not stale:
        st["last_decision_day"] = today
        for pos in list(st["positions"]):
            days_left = (pos["expiry_ms"] - now_ms) / S.DAY_MS
            if S.should_exit_early(pos["mark"], pos["index"], days_left, rate):
                pnl = close_position(client, store, pos, now_ms, "early_exit", pos["index"])
                status["actions"].append({"early_exit": pos["instrument"], "pnl_usd": pnl})
        if not entries_blocked:
            cands = _candidates(client, now_ms, rate, {p["instrument"] for p in st["positions"]})
            status["candidates"] = [c.__dict__ for c in cands[:3]]
            slot = capital_usd * S.SLOT_FRACTION
            for c in cands:
                if len(st["positions"]) >= S.MAX_OPEN:
                    break
                if open_position(client, store, c, slot, now_ms, "entry"):
                    status["actions"].append({"entry": c.name, "net": c.net})
    return _finish(store, status, unrealized)


def _candidates(client: Client, now_ms: int, rate: float, held: set[str]) -> list[S.Candidate]:
    instruments = [i for cur in CURRENCIES for i in client.futures(cur)]
    tickers = {name: tk for cur in CURRENCIES for name, tk in client.tickers(cur).items()
               if S.data_is_fresh(int(tk["timestamp"]), now_ms)}
    return S.entry_candidates(instruments, tickers, now_ms, rate, held)


def _finish(store: Store, status: dict, unrealized: float) -> dict:
    st = store.state
    status.setdefault("state", "running")
    status.update(positions=[{k: p[k] for k in ("instrument", "face", "fut0", "spot0", "opened_at", "entry_net")}
                             for p in st["positions"]],
                  realized_usd=round(st["realized_usd"], 4), unrealized_usd=round(unrealized, 4),
                  round_trips=st["round_trips"], drills=st["drills"], drills_passed=st.get("drills_passed", 0),
                  spot_leg=SPOT_LEG, started_at=st.get("started_at"),
                  loss_cap_usd=S.LOSS_CAP_FRACTION * status.get("capital_usd", CAPITAL_USD))
    store.save()
    (store.root / "status.json").write_text(json.dumps(status, indent=1, default=str))
    return status


# ---------------------------------------------------------------- drill
def drill(client: Client, store: Store, retry: bool = False) -> dict:
    """Mechanics drill: buy coin and short one contract on the nearest BTC future with 30+ days left, then run the
    kill switch and verify flat. Skipped while strategy positions are open, because kill flattens everything.
    With retry=True (the 18:07 UTC timer) it runs only if no drill has passed yet this UTC day, so at most one
    passing drill counts per day."""
    if store.state.get("halted"):
        raise DeribitError("halted; resume after review before drilling")
    now = _now_ms()
    today = _iso(now)[:10]
    if retry and store.state.get("last_drill_pass_day") == today:
        return {"skipped": "a drill already passed today"}
    if store.state["positions"]:
        store.log("events", {"at": _iso(now), "event": "drill_skipped_positions_open"})
        return {"skipped": "strategy positions open"}
    insts = sorted((i for i in client.futures("BTC") if (i["expiration_timestamp"] - now) / S.DAY_MS >= S.MIN_DAYS),
                   key=lambda i: i["expiration_timestamp"])
    inst = insts[0]
    tk = client.ticker(inst["instrument_name"])
    c = S.Candidate(inst["instrument_name"], "BTC", (inst["expiration_timestamp"] - now) / S.DAY_MS,
                    tk["mark_price"] / tk["index_price"] - 1, 0.0, tk["index_price"], tk["best_bid_price"],
                    inst["contract_size"])
    slot = inst["contract_size"] * tk["index_price"] / tk["best_bid_price"] * 1.01  # one contract, small rounding buffer
    pos = open_position(client, store, c, slot, now, "drill")
    store.save()
    opened = bool(pos) and any(p["instrument_name"] == c.name for p in client.positions("BTC"))
    result = kill(client, store, "drill", halt=False)
    store.state["drills"] += 1
    if opened and result["flat"] and not result["errors"]:
        store.state["drills_passed"] = store.state.get("drills_passed", 0) + 1
        store.state["last_drill_pass_day"] = today
    store.save()
    return {"instrument": c.name, "spot_leg": SPOT_LEG, "opened_and_seen_on_exchange": opened, **result}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["cycle", "signal", "drill", "kill", "resume"])
    ap.add_argument("--state-dir", default=str(STATE_DIR))
    ap.add_argument("--retry", action="store_true", help="drill only if no drill has passed yet today (UTC)")
    args = ap.parse_args()
    store = Store(Path(args.state_dir))
    lock = (store.root / ".lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # cycle, drill and kill never run at the same time
    store = Store(Path(args.state_dir))  # reload state once the lock is held
    client = Client()
    if args.command == "signal":
        now = _now_ms()
        rate = _tbill(store, _iso(now)[:10])
        cands = _candidates(client, now, rate, set())
        print(json.dumps({"at": _iso(now), "tbill": rate, "hurdle": rate + S.RISK_PREMIUM,
                          "candidates": [c.__dict__ for c in cands]}, indent=1))
        return
    if args.command == "kill":
        store.kill_flag.touch()
        print(json.dumps(kill(client, store, "manual_kill"), indent=1))
        return
    if args.command == "resume":
        store.kill_flag.unlink(missing_ok=True)
        store.state["halted"] = None
        store.save()
        print("resumed")
        return
    if args.command == "drill":
        print(json.dumps(drill(client, store, retry=args.retry), indent=1))
        return
    print(json.dumps(cycle(client, store), indent=1, default=str))


if __name__ == "__main__":
    main()
