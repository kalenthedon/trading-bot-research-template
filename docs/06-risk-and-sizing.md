# 6. Risk management and position sizing

Most of the failed tests in this repo didn't fail because the idea had no edge. They failed on risk: capital tied up
as margin, liquidations, or one trade carrying the whole result. This guide covers the sizing rules the studies used,
the risk rules they had to pass, and the limits the bot enforces in code.

Files referred to below: the three study registrations in `research/studies/`, `docs/02-paper-to-live-ladder.md`, and
`bots/basis-carry/src/basis_carry/strategy.py` and `runner.py`.

## Lesson 1. How much capital a trade really ties up

A hedged trade (long one leg, short the other) has a **capital multiple**: the cash it ties up per dollar of position.

| Setup | Cash tied up per $1 of position | Capital multiple |
| --- | --- | --- |
| Coin held as collateral, short an inverse future at 1× (Deribit, basis carry v1) | $1 of coin | **1.0** |
| Buy $1 spot, short $1 of a USDT future with 2× margin (Binance, Hyperliquid) | $1 spot + $0.50 margin | **1.5** |

The return has to be divided by it. The studies annualize the locked-in yield like this:

```text
net = (basis − cost) × 365 / days_to_expiry / capital_multiple
```

A worked example: a future 2.0% above spot, 90 days to expiry, 0.6% round-trip cost (2× stressed).

- At 1.0×: (0.020 − 0.006) × 365 / 90 / 1.0 = **5.7% a year**
- At 1.5×: the same trade = **3.8% a year**

Same trade, a third less return, purely from margin. That is why the quarterly basis test failed (see
`docs/04-case-studies.md`): it needed 1.5× capital, which halved the return to 3.0% a year, below
T-bills.

**Takeaway:** always compute the return on the cash tied up, not on the position size, and compare that with T-bills.

## Lesson 2. Position sizing

Every study fixes its sizing in the registration, before any data is seen. Basis carry v1 (`research/studies/
basis-carry-v1-registration.md`, "Sizing and portfolio"):

- **Fixed slots:** each entry uses **25% of starting capital**, with at most **4** positions open.
- **Ranking:** if cash is short, the best candidates (highest `net`) go first.
- **Idle cash earns T-bills,** so a strategy that sits out isn't charged for waiting, and isn't credited with free
  money either.

Why fixed slots of *starting* capital rather than a percentage of the current balance: the position size doesn't
grow after a lucky run, so the backtest can't compound its way into risk it never tested.

The bot uses the same numbers (`strategy.py`):

```python
SLOT_FRACTION, MAX_OPEN = 0.25, 4
```

**Watch the rounding.** Exchanges trade in whole contracts. `short_face_usd()` rounds the hedge to whole contracts,
with a minimum of one. On a small account, one contract can be more than the slot calls for, so check what the
smallest tradable size means for your capital before you go live.

## Lesson 3. Leverage and liquidation

A short futures leg on 2× isolated margin is liquidated after roughly a 45–50% move against it, even if the spot leg
gained the same amount. The hedge is perfect on paper and broken in practice: you are forced out of one leg at the
worst moment.

How the studies tested for it honestly:

- **Liquidation check on bar highs, not closes:** a liquidation counts if the short leg's hourly **high** reaches
  **entry × 1.45** while the trade is open. A price that touched the level and fell back still liquidated you.
- **Zero liquidations is a pass rule,** not a footnote.

What happened:

| Study | Margin setup | Liquidations | Outcome |
| --- | --- | --- | --- |
| Quarterly basis (Binance) | 2× isolated | yes | FAIL |
| Funding rotation (921 perps) | perp shorts on margin | yes | FAIL |
| Basis carry v1, linear venue | 2× isolated | 8 in the design run | linear venue dropped |
| Basis carry v1, inverse venue | 1×, coin collateral | none possible from a rally | PASS |
| Hyperliquid funding carry | 2×, with a rebalance at entry × 1.30 | none | FAIL on return, not risk |

Two fixes, both in the repo:

1. **Remove the liquidation:** hold the coin as collateral and short an inverse future at 1× (basis carry v1). A rally
   raises the collateral as fast as the short loses.
2. **Rebalance before it happens:** close both legs and reopen at the current price when the short reaches
   entry × 1.30 (Hyperliquid study). It works, but each rebalance costs a full round trip, and that cost is counted.

## Lesson 4. Risk rules a test must pass

Risk is part of the pass rules, written before the data is seen. From the registrations:

| Rule | Value | Why |
| --- | --- | --- |
| Maximum drawdown | ≤ 10% of capital (hourly marked) | A strategy you'd abandon in a drawdown never earns its average |
| Liquidations | zero | One liquidation can erase months of carry |
| Single entry loss | ≤ 2% of portfolio capital | No single trade can sink the account |
| Without the best trade | the return bar must still hold | Guards against one lucky trade |

The last rule caught the Hyperliquid study: it beat T-bills by 1.5% a year, but without its single best trade it was
below T-bills. That is concentration risk, and it's invisible if you only look at the total.

## Lesson 5. Hard limits written into the code

Rules a person has to remember get skipped. The bot enforces its limits itself (see `bots/basis-carry/README.md` and
`docs/02-paper-to-live-ladder.md`):

| Limit | Value | What the bot does | Where |
| --- | --- | --- | --- |
| Loss cap | 25% of capital ($125 of $500), realized plus unrealized | flatten and halt | `LOSS_CAP_FRACTION` |
| Daily loss stop | 5% of capital since 00:00 UTC | no new entries today | `DAILY_STOP_FRACTION` |
| Stale data | any price older than 2 minutes | no decisions this cycle | `MAX_DATA_AGE_MS` |
| Kill switch | `runner kill`, or a `deployment/KILL` file | cancel all, flatten, verify flat within 60 s, halt | `runner.py` |
| Reconciliation | exchange positions don't match the bot's records | flatten and halt | `runner.py` |
| Testnet only | any URL other than the testnet | refuse to connect | `deribit.py` |

A halt stays in place until someone runs `runner resume` after a written review. Nothing restarts on its own.

The ladder adds limits on capital itself: rung 2 is a small amount (for example $200–500), and each later step can at
most double the previous one. See `docs/02-paper-to-live-ladder.md`.

## Exercises

1. **Capital multiple.** A perp short on 3× margin hedged with spot: what is the capital multiple? Rework the worked
   example in lesson 1 with it. (Answer: 1 + 1/3 ≈ 1.33; about 4.3% a year.)
2. **Find the loss cap.** Search `runner.py` for `LOSS_CAP_FRACTION`. Read what happens when it's hit, then find the
   test in `bots/basis-carry/tests/test_runner.py` that proves it.
3. **Change a limit, predict, test.** In a copy of the repo, set `MAX_OPEN = 2`. Before running the bot tests, write
   down which ones you expect to change and why. Then run them.
4. **Your own registration.** Add a sizing section and the four risk rules from lesson 4 to your next
   `templates/registration.md` before you look at any data.
