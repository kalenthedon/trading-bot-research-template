# Basis carry v1: ladder rung 1 (Deribit testnet)

The strategy passed its pre-registered holdout (`research/studies/basis-carry-v1-result.md`). This runner is **rung 1** of
the paper → live ladder (Academy module 07): real orders on the **Deribit testnet** to prove the mechanics. No real money is
involved. The client refuses mainnet; rung 2 needs a deliberate code change and written owner approval.

## What it does
- **Every 15 minutes:**
  - Reconcile its state against the exchange. Any mismatch triggers the kill switch and a halt.
  - Mark open positions and enforce the hard limits.
  - Settle expired contracts at the Deribit delivery price.
- **Once a day at 08:00 UTC, the registered rule decides:**
  - Exit early when the remaining yield falls below T-bills.
  - Enter when the net yield is at least T-bill + 3%, using 2× costs, 30+ days to expiry, no contract in its first 24 h, a
    $125 slot ($500 / 4) and at most 4 open.
- **Short leg:** a real IOC limit sell of the inverse future at the best bid.
- **Spot leg:** real. The coin is bought on Deribit spot (`BTC_USDC` or `ETH_USDC`, IOC capped at best ask + 0.2%) before
  the future is sold against what filled. If the future doesn't fill, the coin is sold back. Exits and the kill switch
  sell the coin.
  - Testnet spot books are thin and off-index (1–4%), so testnet P&L is a mechanics check, not evidence.
  - `BASIS_CARRY_SPOT_LEG=virtual` marks the coin at the index instead.

## Hard limits (enforced in code)

| Limit | Value | Action |
|---|---|---|
| Loss cap | 25% of $500 = $125, realized plus unrealized | flatten and halt |
| Daily loss stop | 5% of capital since 00:00 UTC | no entries for the rest of the day |
| Stale data | any price more than 2 minutes old | no decisions this cycle |
| Kill switch | `runner kill`, or a `deployment/KILL` file | cancel all, flatten, verify flat within 60 s, halt |
| Reconciliation | exchange positions ≠ state | flatten and halt |

A halt stays in place until someone runs `runner resume` after a written review.

## Setup (you do this yourself, because it involves credentials)
1. Create an account at **test.deribit.com**. It is separate from the real Deribit and uses test coins only. Request test
   BTC from the testnet faucet.
2. Create an API key: Account → API → Add new key.
   - Scopes: `trade:read_write` and `account:read`.
   - **No `wallet` scope**, so the key cannot withdraw.
   - Set an IP allowlist with your server's IP.
3. On the server, write the key to an env file with a hidden prompt (see `docs/03-safety-and-secrets.md`). The
   systemd units read `/etc/trading-bot/basis-carry.env`.
4. Run `drill` once by hand and check it reports `"flat": true`. Then install and enable the timers in
   `ops/systemd/` (they assume the repo is at `/opt/trading-bot-template`; edit the paths to match yours).

## Commands
```bash
cd bots/basis-carry
PYTHONPATH=src:../.. python3 -m basis_carry.runner signal   # public data only: today's candidates
PYTHONPATH=src:../.. python3 -m basis_carry.runner drill    # 1-contract short, kill, verify flat (mechanics check)
PYTHONPATH=src:../.. python3 -m basis_carry.runner cycle    # what the timer runs
PYTHONPATH=src:../.. python3 -m basis_carry.runner kill     # emergency flatten and halt
PYTHONPATH=src:../.. python3 -m unittest discover -s tests -t .
```

Logs are in `deployment/`: `fills.jsonl`, `trades.jsonl`, `events.jsonl`, `status.json` and `state.json`.

## Rung-1 exit criteria (ladder §2)
- At least 7 days **and** 10 round trips.
- Zero unexplained order errors and zero unreconciled positions.
- Fees within 1.5× of the model.
- At least one kill-switch drill flat within 60 s.

**Daily drill:** `basis-carry-drill.timer` runs a two-leg drill at 12:07 UTC. Under the ladder's drill rule, each
passing drill counts toward the 10 rung-1 round trips. A drill is skipped while strategy positions are open.
`basis-carry-drill-retry.timer` tries again at 18:07 UTC only if no drill has passed that UTC day, so at most
one passing drill counts per day.

**Note:** the signal is often dormant (in late 2026 the best net was 2.5–4.7% against a hurdle of about 7.3%). Signal round trips will only come when the basis
widens. Until then, drills prove the order, fill and flatten mechanics.
