# Basis carry v1: result (2026-11-29)

**Holdout result: PASS (5 of 5 rules, at 2× costs).** It is the first pass in eight pre-registered tests.
- Rules: `basis-carry-v1-registration.md` (commit `8ce3c04`).
- Amendment 1 (skip a contract's first 24 hours) was added in commit `9d0c808`, before any Deribit data was scored.
- Code: `basis_carry_v1.py`, with 8 tests.
- Data: 138 Deribit BTC and ETH monthly and quarterly futures, 2021-01 to 2026-10, in
  `deployment/research_datasets/basis-carry-v1/` (not in Git; hashes in `manifest.json`).

## Holdout (Deribit inverse, coin collateral, 2× costs = 0.60% round trip)

| Measure | Result | Rule |
|---|---|---|
| Entries | 34 | ≥ 10 ✅ |
| Excess over T-bills on deployed capital | **+10.3%/yr** | ≥ 3% ✅ |
| Same, without the best trade | +9.7%/yr | ≥ 3% ✅ |
| Portfolio, start 1.00 (cash in T-bills when idle) | **1.596** vs 1.218 for T-bills only | beats T-bills ✅ |
| Liquidations / worst trade | 0 / **+0.17%** of capital (every trade was positive) | none, ≥ −2% ✅ |

- **Deployment:** 3.1 capital-years over 5.8 years. The positions are idle about half the time.
- **Exits:** 32 early exits (the basis converged, so the position was closed and the capital redeployed) and 2 held to
  expiry.
- **P&L by entry year** (fraction of capital): 2021 +0.198, 2022 +0.021, 2023 +0.021, 2024 +0.120, 2025 +0.050.
  Every year was positive, with most of the gain in bull years.
- **At 1× costs (information only):** 42 entries, +10.8% a year excess, portfolio 1.639.

## Design check (Binance linear, 2× margined short, information only)
- 33 entries; +6.7% a year excess on deployed capital; portfolio 1.289 vs 1.218.
- **8 liquidations** in rallies of 45% or more, so rule 4 would have failed.
- **Conclusion:** trade the coin-collateral (inverse) structure. Linear venues need portfolio margin, where spot counts
  as collateral, or a larger margin buffer before they can be used.

## Checks on the result
- **Dollar vs USDT index:** an hour before expiry, Deribit futures and Binance USDT spot agree within ±0.15% (median
  0.00%, n = 136). Using USDT spot as the index does not create the basis.
- **Listing-day artefact:** removed by amendment 1. Before the fix, a new contract's first open was 4–13% rich.
- **What this does not cover:**
  - Exchange default and withdrawal freezes. The 3% premium in the hurdle is meant to pay for that risk.
  - Execution: the test assumes fills at hourly opens, with a 0.30% round trip doubled to 0.60%.
  - Funding the coin purchase off-exchange.
- **Disclosed limitation:** the holdout covers the same years as the design period. It shows the result replicating on
  a second venue, not in a new period. Rung 1 is the forward test.

## Current state and next step
- **Live:** the basis is dormant. On 2026-11-29 the best net was 4.6% against a 7.27% hurdle.
- **Signal frequency:** in the holdout it fired in every year from 2021 to 2025, including mid-2025. It is not only a
  bull-burst signal.
- **Ladder:** the strategy moves to rung 1 (`paper-to-live-ladder.md`). The runner will be built for **Deribit testnet**
  using the inverse structure. It is armed and waiting, and starts when the signal fires.
  - At rung 2 it would trade with **$500** under the two-leg figure, with a 25% loss cap.
- **Scanner fix needed:** the live scanner still uses a 1.1× capital multiple for every venue. It must use the
  registered figures, 1.0× for inverse venues and 1.5× for linear ones, so its alerts match this rule.
