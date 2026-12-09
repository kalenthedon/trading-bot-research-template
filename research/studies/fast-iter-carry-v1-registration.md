# Fast-iteration carry v1: registration (written before any data was examined)

Sprint plan: `2026-11-22-two-week-fast-iteration-plan.md`. Data: `fast_iter_download_crypto_v1.py`
→ `deployment/research_datasets/free-crypto-20261122/` (not in Git; `manifest.json` holds SHA-256 hashes).
This file is committed before any backtest is run. The git commit time is the registration time.

## Periods
- **Design:** 2021-01-01 to 2023-12-31. Used **only** to check the code is correct (no bugs, sensible fills).
  No rule or number below may change because of design-period results.
- **Holdout:** 2024-01-01 to 2026-10-31. Scored once per idea.

## Costs (Binance base tier, all fills assumed taker)
- Fees: spot 0.10%, USDⓈ-M perp or quarterly 0.05%. Delivery settlement is charged as a 0.05% exit.
- Slippage: 0.02% per fill.
- **Base round trip (two legs, entry plus exit): 0.38% of notional.** Decisions use the **2× stress: 0.76%**.
- Capital per sleeve = spot notional N + perp margin N/2 (2× leverage on the short) = **1.5N**. Idle cash earns 0
  (conservative).

## Idea A: delta-neutral funding carry (BTCUSDT, ETHUSDT, SOLUSDT perps)
- **Position:** long Q spot, short Q perp, with Q fixed at entry. No rebalancing while open.
- **Signal** at each funding timestamp: `S7` = sum of the funding rates over the trailing 7 days.
- **Enter** when flat and `S7 > 0.0038`. **Exit** when the sum of funding over the trailing 3 days is below 0.
- **Fills:** the open of the next 1h bar after the signal timestamp (spot and perp klines).
- **Funding:** the short receives `rate × Q × mark` at each funding timestamp while open (and pays if the rate is negative).
- **Portfolio:** three equal-capital sleeves; reported return = the average of the sleeves.

## Idea B: quarterly basis held to expiry (BTCUSDT, ETHUSDT quarterlies)
- **For each quarterly contract C:** at 08:00 UTC on the day after the previous quarterly expiry (or C's first bar, if
  later), observe the future and spot opens.
- **Enter** only if `F/S − 1 > 0.0076` (the basis covers the stressed round-trip cost). Long Q spot, short Q of C.
- **Hold to expiry.** The future settles at the index price (Binance indexPriceKlines, the 07:00–08:00 UTC bar close on
  expiry day). The spot leg is sold at the spot close of the same bar.
- **Portfolio:** two equal-capital sleeves (BTC, ETH).

## Risk marking (both ideas)
- Equity is marked hourly with **both legs at the bar close** (same moment). *(Amendment 2; originally spot at the
  bar low and short at the bar high.)* The liquidation check below still uses the short leg's bar high.
- **Liquidation event:** the short-leg mark exceeds entry × 1.45 while open (approximately the 2× isolated-margin
  liquidation level).

## Pass rules (holdout, 2× cost stress, decided per idea on the portfolio, never on a chosen asset)
1. Annualized net return on capital **exceeds the mean 13-week T-bill coupon-equivalent yield** (U.S. Treasury daily
   bill rates) over the holdout. *(Amendment 1, below.)*
2. Net return is positive in **at least 7 of the 11** full holdout quarters (2024Q1–2026Q3).
3. Maximum drawdown of hourly-marked portfolio equity is **≤ 10%** of capital.
4. **Zero** liquidation events.
5. Minimum activity: A has **≥ 6** completed round trips across sleeves; B has **≥ 10** entered contract positions.

All five must hold. Base-cost (1×) results are reported for information only.

## Outcomes
- **Pass:** go to Hyperliquid testnet (plan week 2). First compute A's signal on Hyperliquid's own hourly funding history
  for information, to check whether the live venue offers the same carry.
- **Fail:** the idea is closed. A changed idea is a new registration with a new holdout. No re-runs with altered
  numbers.
- **Code bugs** found after scoring may be fixed only if the fix doesn't change any rule above, and the bug and fix
  are written up next to the result.

## Amendments (all made before any backtest was run)
1. **2026-11-22, hurdle source.** FRED's CSV endpoint (DTB3) times out for scripted downloads. The hurdle now uses the
   U.S. Treasury daily bill rates, 13-week **coupon equivalent**. That is the primary source, and it is slightly higher
   than DTB3's bank-discount basis, so the change can only make rule 1 stricter.

## Data received (day 1, integrity only, no returns computed)
- Binance: 1,242 archive files, all matching publisher checksums. The 74 absent files are months before a quarterly
  contract listed (expected). 1h bars are about 51,100 of 51,120 expected hours per series; the few gaps match exchange
  maintenance. Funding events: BTC 6,390, ETH 6,390, SOL 6,465. 50 quarterly contracts (BTC and ETH, 2021-03 to 2027-03).
- Hyperliquid: 30,407 hourly funding rows each for BTC, ETH and SOL (May 2023 to now).
- Treasury: daily bill rates, 2021–2026.
- Gap handling for day 2: carry forward the last bar's prices across missing hours; never fill funding events.
2. **2026-11-22, equity marking (found in the design-period code check, before any holdout run).** Marking spot at the
   hourly low and the short at the same hour's high combines two prices that never occur together. In crash hours
   this records losses a hedged position cannot have: on 2021-05-19 SOL traded 26.5–44.3 within one hour, which
   produced a phantom −373% of capital. Both legs are now marked at the bar close. This changes the measurement used by
   rules 2 and 3 only. Entries, exits, costs, the hurdle and the (strict, intrabar-high) liquidation rule are unchanged.
   This is a rule change made after seeing design-period output. It is justified because it corrects an impossible
   measurement, not performance; it is disclosed here because it reduces how independent the holdout is.
