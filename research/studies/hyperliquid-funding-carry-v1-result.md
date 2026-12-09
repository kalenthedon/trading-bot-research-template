# Hyperliquid funding carry v1: holdout result (2025-01 to 2026-10), scored once on 2026-12-10

Rules: `hyperliquid-funding-carry-v1-registration.md` (registered at `981e35c`; amendment 1 and code at `6489c20`,
both committed before any real data was run). Full output: `results/hyperliquid_funding_carry_v1_holdout.json`.

## Decision: FAIL, and the funding-carry line is closed

| Rule (2× costs) | Result | Needed | |
|---|---|---|---|
| 1. Activity | 6 entries | ≥ 6 | ✓ |
| 2. Excess over T-bills on deployed capital | **+1.46%/yr** (5.62% vs 4.16%) | ≥ 3.0% | ✗ |
| 3. Portfolio beats T-bills | 7.91% vs 7.32% | above | ✓ |
| 4. Quarters positive (portfolio) | 7 of 7 | ≥ 5 | ✓ |
| 5. Max drawdown, liquidations | 0.42%, 0 | ≤ 10%, 0 | ✓ |
| 6. Rule 2 without the best trade | **−0.27%/yr** | ≥ 3.0% | ✗ |
| 7. Without ETH (BTC + SOL) | **+2.12%/yr** excess | ≥ 3.0% and beats T-bills | ✗ |

At base (1×) costs, for information only: +3.07%/yr excess (barely over the bar), +2.45% without the best trade.

## What we learned
- **Hyperliquid paid more than Binance, but not enough.** On deployed capital it earned 5.6% a year after 2× costs,
  against 3.5% for the same idea on Binance. It beat T-bills by 1.5%, half the 3% needed to justify self-custody and
  smart-contract risk.
- **One trade carried it.** A BTC position held from May to December 2025 earned 4.3% of sleeve capital. Without it,
  the strategy lost to T-bills.
- **Funding dried up again.** No position opened in 2026 at all (Q1–Q3 2026 had zero strategy P&L). That is the same
  pattern as Binance from 2025Q2: crowded basis trades have competed the carry away.
- **Rule 4 passed only because of idle T-bill interest.** Strategy-only P&L was positive in 4 of 7 quarters (the other
  three were flat). Rule 4 was read literally, as registered; it did not change the decision.
- **Risk was tiny** (0.42% drawdown, no liquidations, 2 rebalances). As with Binance, the problem is return, not risk.

## Interpretations and disclosures
- Code interpretations (time-window sums, funding timing, entries exclude rebalance reopens, rule 4 on the registered
  portfolio) are in the module docstring, committed before the run.
- ETH prior exposure (2026-09-28 directional study) was handled by rule 7; the test fails with or without ETH.
- Three design-period BTC funding values were seen while checking the data schema (disclosed in amendment 1).
- The design-period run was a code check only: hedge error ≤ 0.22% of capital per trade, costs as modelled, no bugs.

## Next
- Close funding carry on both venues. A new carry idea needs a different mechanism and unseen data.
- Basis carry v1 stays the only candidate (rung 1 on Deribit testnet).
