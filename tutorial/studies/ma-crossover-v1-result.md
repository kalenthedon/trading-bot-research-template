# BTC moving-average crossover v1: holdout result (2022–2025), scored once

Rules: `ma-crossover-v1-registration.md` (committed `b1c32fc`, before any data was downloaded). Code and tests
committed `de461a8`, also before the download. Full output: `../results/ma_crossover_v1_holdout.json`.

## Decision: FAIL

| Rule (2× costs) | Result | Needed | |
|---|---|---|---|
| 1. Activity | 9 round trips | ≥ 8 | ✓ |
| 2. Beats T-bills + 3% | **+25.1% a year** | ≥ 7.2% (T-bills 4.2% + 3%) | ✓ |
| 3. Max drawdown | **40.3%** | ≤ 25% | ✗ |
| 4. Rule 2 without the best trade | **+2.5% a year** | ≥ 7.2% | ✗ |
| 5. Both halves beat T-bills | 2022–23: ×1.37 vs ×1.08; 2024–25: ×1.79 vs ×1.10 | both | ✓ |

At base (1×) costs, for information only: +25.9% a year, 39.8% drawdown, +3.1% without the best trade.

For comparison only (not a pass rule): simply holding BTC over the same period returned +17.3% a year, with a 66.9%
drawdown.

## Why a +25% strategy fails

- **One trade made almost all the money.** It was held from October 2023 to May 2024 and returned +122%. The other
  eight trades: three winners (+28%, +46%, +15%) and five losers (−15%, −15%, −14%, −17%, −8%). Remove the best trade
  and the strategy earns 2.5% a year, less than T-bills.
- **It still lost 40% at its worst.** The crossover gets out late: by the time the 20-day average crosses below the
  100-day, much of a fall has already happened. A 40% loss is more than most people can sit through, which is why
  rule 3 exists.
- **The headline number is real but fragile.** If the one big rally had come at a slightly different time, or been
  missed by a few days of signal lag, the result would look very different. That is what "it depends on one trade"
  means.

## What this teaches

1. **Write the risk rules before you see the return.** Seeing "+25% a year" first makes it very tempting to explain
   away the 40% drawdown.
2. **Always test without the best trade.** Trend-following returns often come from a few huge trades. That isn't
   wrong, but you must know whether you are relying on luck you can't repeat.
3. **Beating buy-and-hold isn't the same as passing.** This beat holding BTC (+25% vs +17% a year, with a smaller
   drawdown), and it still isn't safe to trade by these rules.
4. **A fail closes this version.** Trying 30/150 averages or adding a stop-loss is a new idea: write `v2`, register
   it, and test it on data you haven't seen (see `../EXERCISES.md`).
