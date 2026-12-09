# Basis carry v1: registration (2026-11-29, written before any Deribit data was downloaded or returns computed)

**Goal:** turn the S1 basis scanner (`basis-scanner-v1-rules.md`) into a tradeable rule that can enter ladder rung 1
(`paper-to-live-ladder.md`).

**How this differs from failed Idea B** (`fast-iter-carry-v1`): B entered on one fixed date per quarter whatever the
yield. V1 enters only when the locked-in yield clears T-bill + 3% after costs, holds as many contracts as qualify, and
leaves idle cash in T-bills.

**Venues:** the owner confirmed on 2026-11-29 that all three venues are legally usable: Binance, Bybit and Deribit.

## Data and periods
- **Design (code check only; already seen):** Binance USDⓈ-M BTC and ETH quarterlies against Binance spot, 2021-01-01
  to 2026-10-31. The scanner replay and Idea B have already exposed this data, so it cannot count as evidence.
- **Holdout (scored once):** Deribit BTC and ETH dated futures, monthly and quarterly, from
  `history.deribit.com` (free, hourly), against Binance spot as the index, 2021-01-01 to 2026-10-31.
  - Before this commit, only availability was checked: the instrument list (580 expired BTC futures) and one 25-bar
    candle request. No basis or return was computed.
  - **Disclosed limitation:** the holdout covers the same calendar years as the design period. It tests whether the
    result replicates on a different venue, not in a new period. The forward test is rung 1.
- Bybit is excluded from the backtest because its API does not serve expired dated contracts. Live, it trades under
  the linear-venue rules below.
- T-bills: the 13-week coupon-equivalent rate from the U.S. Treasury, as in the scanner. On days with no print, the
  latest rate from the previous 10 days is used.

## Position mechanics
- **Inverse venue (Deribit):**
  - Hold the coin as collateral and short an equal USD notional of the inverse future at 1×.
  - The P&L is the USD basis; a rally does not liquidate a 1× short inverse hedged with coin.
  - Capital multiple **1.0**.
- **Linear venues (Binance, Bybit):**
  - Buy spot notional N, and short N of the USDT future with **0.5N in USDT margin** (2× isolated).
  - Capital multiple **1.5**.
  - **Liquidation check:** a futures hourly high at or above **entry × 1.45** while open counts as a liquidation. The
    short is closed at that price and the spot is sold at the same bar's close, with 2× exit costs on both legs.
  - The rule is the same as Idea B's.

## Signal (checked daily at 08:00 UTC, using hourly open prices)
- For each contract with **at least 30 days** to expiry:
  - `basis = futures open / spot open − 1`
  - `net = (basis − cost) × 365 / days_to_expiry / capital_multiple`
- **Enter** when `net ≥ T-bill + 3.0%`, and no position in that contract is already open.

## Sizing and portfolio
- Portfolio capital is 1.0. Each entry uses **25% of the starting capital** (spot plus margin), with at most 4
  positions open.
- If cash is short, entries are taken highest `net` first.
- Cash that is not deployed earns the daily T-bill rate.

## Exit
- **Default:** hold to expiry. Both legs settle at the spot open of the expiry hour (Deribit expires at 08:00 UTC; Binance
  quarterlies at 08:00 UTC).
- **Early exit:** checked daily at 08:00 UTC. Close both legs when both of these hold:
  - the remaining annualized basis, `(basis_now − exit_cost) × 365 / days_left / capital_multiple`, is below the T-bill rate;
  - more than 7 days remain.
- Freed capital can re-enter under the same signal from the next day.

## Costs
- **Base 0.30% round trip** of notional (the scanner's figure), split 0.15% at entry and 0.15% at exit or settlement.
  An early exit pays the full exit share.
- **Decisions use the 2× stress (0.60%)** in both the signal and the P&L. Base-cost results are reported for
  information.

## Pass rules (Deribit holdout, 2× costs, whole portfolio; all must hold)
1. **Activity:** at least **10** entries.
2. **Excess on deployed capital:** the annualized return on capital-days deployed, minus the T-bill rate over the same
   days, is **≥ 3.0%**.
3. **Portfolio beats T-bills:** total portfolio return (idle cash included) is above holding T-bills for the whole
   period.
4. **No liquidations** on the inverse venue, and no single entry losing more than **2% of portfolio capital**.
5. **Not one trade:** rule 2 still holds with the single best entry removed.

## Outcomes
- **Pass:** build the rung-1 runner (kill switch, loss cap, Deribit testnet). It is armed and waiting; it starts when
  the live scanner fires.
- **Fail:** the basis line closes. A changed idea needs a new registration and new data.
- The design-period run checks the code only. Its numbers do not change any rule above.

## Amendment 1 (2026-11-29; found in the design-period code check, before any Deribit data was scored)
- **Problem:** a new contract's first hourly open is an opening-auction price that the market immediately corrects. On
  Binance's 2024-09-27 listing, the BTC Mar-2025 future opened at a 12.8% basis but traded at 4.1% four hours later.
  Both venues list new contracts at 08:00 UTC, which is the signal time, so the rule entered at prices nobody could
  have traded at.
- **Change:** no entry in a contract during its first **24 hours** of bar history.
- **Unchanged:** every threshold, cost, the hurdle, sizing, exits and pass rule.
- **Disclosure:** the design run also showed that the linear venue has 8 liquidations (rule 4). This amendment does
  not touch that; it measures data quality only.
