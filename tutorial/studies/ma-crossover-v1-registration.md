# BTC moving-average crossover v1: registration (written before any data was downloaded)

This is the worked example for `tutorial/README.md`. It is committed before the data is downloaded; the commit time is
the registration time.

## Why this might work
- **The claim:** trends persist. When the 20-day average price is above the 100-day average, BTC tends to keep
  rising, so holding BTC then and cash otherwise should beat simply holding cash.
- **Why to doubt it:** this is one of the most widely known rules in trading. If it worked after costs, many people
  would already be trading it away.

## Prior exposure (disclosed)
- Everyone who follows crypto knows the rough history: a crash in 2022, a strong rise in 2024. That is general
  knowledge, not a look at this dataset, but it can bias choices. To limit that, the averages (20 and 100 days) are
  textbook defaults, not tuned, and the pass rules demand a margin over T-bills.
- Availability checks before writing this file: the Binance archive and Treasury CSV URLs return files. No prices or
  returns were looked at.

## Data
- **Prices:** Binance spot BTCUSDT daily candles from `data.binance.vision` monthly archives, August 2017 to December
  2025, each verified against its published `.CHECKSUM` file.
- **Cash rate:** U.S. Treasury daily bill rates, 13-week coupon equivalent, from `home.treasury.gov`.
- `tutorial/download_data.py` saves both under `data/tutorial/` with a `manifest.json` of SHA-256 hashes.

## Periods
- **Design:** 2018-01-01 to 2021-12-31. Code check only. No rule may change because of design results.
- **Holdout:** 2022-01-01 to 2025-12-31. Scored **once**.
- Each period starts in cash. The averages may use price history from before the period starts.

## Rules
- **Signal (each day's close):** `fast` = average of the last 20 daily closes; `slow` = average of the last 100.
- **Target:** hold BTC when `fast > slow`, otherwise hold cash.
- **Fills:** at the **next day's open**, with the whole account (no leverage, no shorting).
- **Cash** earns the T-bill rate (the latest published rate ÷ 365 per calendar day). Holding BTC earns no interest.
- **Period end:** an open position is sold at the last day's close.

## Costs
- Fee 0.10% plus slippage 0.05% per side = **0.15% per side, 0.30% per round trip**.
- **Decisions use the 2× stress: 0.30% per side, 0.60% per round trip.** 1× results are for information only.

## Pass rules (holdout, 2× costs; all must hold)
1. **Activity:** at least **8** completed round trips.
2. **Beats T-bills with a margin:** the annualized (compound) return is at least the average T-bill rate over the
   holdout **plus 3%**.
3. **Risk:** maximum drawdown of daily closing equity is **≤ 25%**.
4. **Not one trade:** rule 2 still holds when the single best trade's return is replaced with 0%.
5. **Both halves:** 2022–2023 and 2024–2025 each beat holding T-bills over the same half.

## Outcomes
- **Pass:** a testnet runner (rung 1 of the ladder). Never real money directly.
- **Fail:** the idea is closed. Different averages or extra filters are a **new registration** with new unseen data,
  never a re-run of this holdout.
