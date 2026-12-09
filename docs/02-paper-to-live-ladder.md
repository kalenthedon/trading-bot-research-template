# 2. The paper → live ladder

A strategy moves up **one rung at a time**. Failing a rung sends it back to research. It is never retried at the same
rung with new parameters.

## Rungs

| Rung | What runs | Capital | Minimum length | Purpose |
|---|---|---|---|---|
| 0 | Historical holdout (pre-registered, scored once) | none | — | Is there an edge after 2× costs? |
| 1 | Testnet or paper trading on live data | none | 7 days **and** 10 round trips | Do the mechanics work: orders, fills, fees, kill switch? |
| 2 | Micro live | small (e.g. $200–500) | 30 days **and** 50 round trips | Does the edge survive real fills? |
| 3 | Small live | larger (e.g. $1,000) | 30 days **and** 50 more round trips | Does it hold at a size worth running? |
| 4 | Scaled | at most 2× the previous rung per step | 30 days per step | Grow while capacity checks hold |

Day counts and trade counts are both minimums. A strategy that can't produce enough round trips in a reasonable time
fails for insufficient activity.

**Mechanics drills.** A strategy whose signal is quiet may need months to reach 10 round trips. At rung 1 only, a
drill can count: open the smallest real position, run the kill switch, and pass only if the account is verifiably flat
within 60 seconds with no errors. Drills never count toward rungs 2 or 3.

## Gates

**Rung 1** needs: a rung-0 pass, a runner with a kill switch tested by triggering it, and a written expected-results
band (the per-trade mean and drawdown the holdout predicts).

**Rung 2** needs:
- Rung 1 complete, with zero unexplained order errors and zero unreconciled positions.
- Every testnet fill matched to an exchange record, with fees within 1.5× of the model.
- Written approval from the account owner, naming the venue and the amount.
- Confirmation that the venue is legal for the owner to use.

**Rung 3** needs, on real rung-2 fills:
- At least 50 round trips over at least 30 days.
- Net P&L after all costs above T-bills on the capital deployed.
- Profit factor ≥ 1.2, and both chronological halves positive.
- Realized cost per trade no more than 2× the model. Above that, the backtest no longer describes reality.
- No kill-switch trip caused by a bug.

## Hard limits on every live rung (enforced in code, not by hand)

- **Loss cap:** stop entries and flatten when cumulative loss reaches 25% of the rung's capital. Restarting needs a
  written review.
- **Daily stop:** no new entries for the rest of the day after losing 5% of the rung's capital.
- **Position limit:** never more than the rung's capital.
- **Kill switch:** one command or file flag that cancels orders and flattens within 60 seconds, tested at the start of
  every rung.
- **Stale-data stop:** no entries if market data is more than 2 minutes old.
- **Trade-only keys:** no withdrawal permission, and an IP allowlist where the venue supports it.

`bots/basis-carry/` implements all of these.

## Never automatic

Moving to real money is always a human decision, written down. No code should promote itself to live trading.
