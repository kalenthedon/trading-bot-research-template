# Hyperliquid funding carry v1: registration (written before any Hyperliquid funding data was examined)

Approved by the owner on 2026-12-09 ("Yes, register the Hyperliquid test"). This file is committed before any backtest
is run, and the git commit time is the registration time. Code, design check and the one holdout run come after.

## Why this test
- Basis carry v1 passed but its signal is dormant (best net about 2.5% against a 7.4% hurdle). A second candidate that
  can trade sooner reduces dependence on one signal.
- Funding carry already **failed on Binance** (fast-iter carry v1, idea A: +3.48% a year at 2× costs against a 4.39%
  T-bill hurdle; flat for six quarters from 2025Q2 because funding stayed too low to enter). This test asks one
  question: **did Hyperliquid's funding pay enough more than Binance's to clear the hurdle after costs?**
- Hyperliquid funding is hourly, and its traders are more retail-heavy. Its formula includes a fixed interest
  component (public documentation), so funding tends to stay positive unless the premium turns negative.

## Prior exposure (disclosed)
- **ETH:** `bots/crypto/src/analysis/eth_funding_extremes_v5.py` (2026-09-28) used Hyperliquid ETH hourly funding up to
  2026-09-28. It looked at funding **extremes** for a directional ETH trade, not carry returns, and it failed for
  insufficient activity. Rule 7 below makes the decision robust to this: the test must also pass without ETH.
- **BTC and SOL:** Hyperliquid funding was downloaded on 2026-11-22 (fast-iter sprint) and checked for integrity only
  (row counts and hashes). No values were analysed.
- **Binance funding** over the same period is known (it was low from 2025Q2). Venues' funding is correlated, so the prior
  chance of passing is modest.
- **Availability checks made before writing this file** (no prices or funding values looked at): Hyperliquid funding
  history starts May 2023; Hyperliquid serves only the last 5,000 hourly candles (since 2026-05-15); spot pairs
  UBTC/USDC, UETH/USDC and USOL/USDC exist.

## Data
- **Funding:** Hyperliquid `fundingHistory` for BTC, ETH and SOL, hourly, from
  `deployment/research_datasets/free-crypto-20261122/hyperliquid/fundingHistory/` (SHA-256 in that `manifest.json`).
- **Prices:** Hyperliquid hourly candles don't go back far enough, so **Binance 1h klines** from the same dataset stand in:
  spot klines for the long leg, USDⓈ-M mark-price klines for the short leg's mark. Both legs are hedged, so a small
  venue price difference mostly cancels. This is disclosed as a limitation.
- **T-bill:** U.S. Treasury daily bill rates, 13-week coupon equivalent (same dataset).
- **Gaps:** carry the last bar's prices forward across missing hours; never fill missing funding rows (no payment).

## Periods
- **Design:** 2023-05-12 (first funding row) to 2024-12-31. Used **only** to check the code (no bugs, sensible
  fills). No rule or number below may change because of design-period results.
- **Holdout:** 2025-01-01 to 2026-10-31 (the end of the price data). Scored **once**. Seven full quarters: 2025Q1 to
  2026Q3.

## Position and signal (per coin: BTC, ETH, SOL)
- **Position:** long Q coin on spot, short Q of the Hyperliquid perpetual. Q is set at entry so that the spot notional
  plus short margin uses the sleeve's whole capital.
- **Signal** at each hourly funding timestamp: `S7` = sum of the last 168 hourly funding rates.
- **Enter** when flat and `S7 > 0.0037` (the base round-trip cost below).
- **Exit** when the sum of the last 72 hourly funding rates is below 0.
- **Fills:** the open of the next 1h bar after the signal hour (Binance spot open for the long, Binance mark-price open
  for the short).
- **Funding:** at each hourly timestamp while open, the short receives `rate × Q × mark` (Binance mark close of that
  hour); it pays when the rate is negative.
- **Rebalance (risk rule):** if the short's hourly mark close reaches **entry × 1.30**, close both legs and reopen at
  the next bar's open at the current price, paying a full round trip. This addresses the liquidations that failed the
  Binance test; it is fixed here, before any data is seen.

## Costs (Hyperliquid base tier, all fills taker, conservative spot fee)
- Perp taker 0.045%; spot taker **0.10%** (above Hyperliquid's base spot fee, so it also covers holding spot on another
  venue); slippage 0.02% per fill.
- **Base round trip, both legs, entry plus exit: 0.37% of notional.** Decisions and P&L use the **2× stress: 0.74%**.
  The entry threshold stays at the base figure, as in the Binance test.
- **Capital per sleeve:** spot notional N plus short margin N/2 (2× isolated) = **1.5N**.

## Portfolio
- Capital 1.0, split into three equal sleeves (BTC, ETH, SOL). A sleeve's capital is either fully in its position or
  idle. **Idle cash earns the daily T-bill rate**, as in basis carry v1.
- Equity is marked hourly with both legs at the bar close.
- **Liquidation event:** the short's hourly mark high exceeds entry × 1.45 while open (about the 2× isolated level).

## Pass rules (holdout, 2× costs, whole portfolio; all must hold)
1. **Activity:** at least **6** entries across the three sleeves.
2. **Excess on deployed capital:** the annualized return on capital-days deployed, minus the T-bill rate over the same
   days, is **≥ 3.0%**. (Same bar as basis carry v1; the extra 3% pays for self-custody and smart-contract risk.)
3. **Portfolio beats T-bills:** total portfolio return (idle cash included) is above holding T-bills for the whole
   holdout.
4. **Consistency:** net return positive in at least **5 of 7** full holdout quarters.
5. **Risk:** maximum drawdown of hourly portfolio equity **≤ 10%**, and **zero** liquidation events.
6. **Not one trade:** rule 2 still holds with the single best round trip removed.
7. **Without ETH:** rules 2 and 3 still hold for a two-sleeve portfolio of BTC and SOL only (prior-exposure check).

Base-cost (1×) results are reported for information only.

## Outcomes
- **Pass:** rung 1 on Hyperliquid testnet under the paper → live ladder (kill switch, loss cap, trade-only API
  wallet). Any real money still needs rung-2 gates and the owner's written approval.
- **Fail:** the funding-carry line is closed on Hyperliquid too. A changed idea needs a new registration and unseen
  data.
- **Code bugs** found after scoring may be fixed only if the fix changes no rule above; the bug and the fix are written
  up next to the result.

## Amendment 1 (2026-12-10; found by unit tests on synthetic data, before any real data was run)
- **Problem:** the entry and exit rules can both be true at once: the 7-day sum is still above 0.0037 while the 3-day
  sum is already negative. As written, the strategy would enter, exit at the next funding hour, and re-enter, paying a
  round trip every two hours until the 7-day sum fell.
- **Change:** enter only when the 7-day sum is above 0.0037 **and** the 3-day sum is not negative (the exit condition
  does not hold).
- **Unchanged:** every threshold, cost, period, sizing rule and pass rule.
- **Disclosure:** while checking the data's schema, three design-period BTC funding values from May 2023 were seen.
  The design period is a code check only, and the holdout is untouched.
