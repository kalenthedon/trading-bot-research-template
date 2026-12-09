# S1 basis scanner v1: rules (fixed before the scanner or replay was built)

Plan: `2026-11-23-crypto-next-systems.md`. The return of cash-and-carry held to expiry is known at entry: the entry
basis minus costs. The scanner only decides **whether the locked-in yield is worth the exchange and operational
risk**. It never places orders.

## Universe
- BTC and ETH dated futures on **Binance** (USDⓈ-M quarterlies), **Bybit** (USDT linear dated) and **Deribit**
  (inverse dated), through free public APIs. OKX doesn't resolve from the current network; add it if it becomes
  reachable.
- Ignore contracts with **under 30 days** to expiry (short tenors make the annualized figure noisy).

## Calculation per contract
- `basis = futures mark / venue index − 1`
- **Costs: 0.30% round trip.** Spot buy and sell about 0.20%, plus futures maker entry and settlement about 0.10%.
  This single conservative figure is used for all venues.
- **Capital multiple: 1.1×** (spot as collateral for the short, with margin topped up as price moves).
- `net_annualized = (basis − 0.003) × 365 / days_to_expiry / 1.1`

## Signal
- **Hurdle = latest 13-week T-bill coupon-equivalent yield (U.S. Treasury) + 3.0%.** The 3% is compensation for
  exchange-default and operational risk.
- `net_annualized ≥ hurdle` → **CANDIDATE**. Otherwise → no trade.
- A candidate is a prompt for a human decision, not an order. Real-capital promotion stays manual.

## Historical replay (information only, does not tune anything)
Using the downloaded Binance hourly quarterly and spot data (2021-01 to 2026-10), at 08:00 UTC each day: compute the
same `net_annualized` for every listed quarterly with at least 30 days left, using futures open over spot open
(no historical index for quarterlies) and that day's T-bill rate. Report how often and when the signal fired, and the
yields locked in. The threshold and costs above don't change based on the replay.

## Results (2026-11-23)
- **Live scan:** the 13-week T-bill is 4.23%, so the hurdle is 7.23%. **0 candidates.** The best is BTC Sep-2027 on Bybit
  and Deribit at **4.6% net**, only just above T-bills. OKX isn't reachable from this network.
- **Replay (information only, Binance 2021-01 to 2026-10):** a candidate on **611 of 2,127 days (29%)**, clustered in
  bull bursts: 2021 (222 days, with ETH Mar-2021 net yields above 60%), 2024 (273 days, including 84 in Q1), and
  **9 days since 2025Q2**. This is a wait-for-the-burst system: idle now, with value in catching the next euphoric
  period. Idea B entered on one fixed date per quarter; the scanner can enter on any day the yield is rich.
- **Operational next step:** run the scan hourly on the droplet and send an alert when a candidate appears. Before any
  real position: confirm venue access from your location, collateral and margin top-up mechanics, and settlement
  handling.

## Amendment (2026-11-29): signal aligned with the basis carry v1 trade rule
Basis carry v1 (`basis-carry-v1-result.md`) passed its Deribit holdout, so the scanner now uses that rule's figures. That way an alert means
the registered rule would enter:
- **Costs in the signal:** 0.60% round trip (the 2× stress), up from 0.30%.
- **Capital multiple by venue:**
  - 1.0× on Deribit (coin collateral, inverse);
  - 1.5× on Binance and Bybit (2× margined linear short).

  This replaces the flat 1.1×.

The hurdle is unchanged at T-bill + 3%.
