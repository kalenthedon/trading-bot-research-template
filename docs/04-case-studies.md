# 4. Case studies: nine tests, one pass

Every test below was registered before its holdout data was examined, scored once at 2× costs, and judged against
T-bills. All of it used free public data.

| # | Idea | Market | Result | Why |
|---|---|---|---|---|
| 1 | Funding carry (spot long, perp short) | Binance BTC/ETH/SOL | FAIL | +3.5%/yr vs 4.4% T-bills; funding too low to enter from 2025 |
| 2 | Quarterly basis held to expiry | Binance BTC/ETH | FAIL | +3.0%/yr; 1.5× capital per unit of notional halved the return; liquidations |
| 3 | Liquidation reversal | Binance BTC/ETH/SOL | FAIL | +0.07% per trade, t = 0.10; no edge after costs |
| 4 | Market making (favorite-longshot cells) | Polymarket | FAIL | Positive per market, but −108%/yr capital-weighted |
| 5 | Market making v2 (fills ≥ 24 h before end) | Polymarket | FAIL | −1.2% per market on unseen markets; the sign keeps flipping |
| 6 | Cross-sectional funding rotation, 921 perps | Binance | FAIL | 2.3%/yr vs 4.4% T-bills, liquidations, 2025 negative |
| 7 | Creator track record | Solana memecoins | FAIL | 352 trades, −20% per trade, profit factor 0.44 |
| 8 | **Cash-and-carry, dated futures to expiry** | **Deribit BTC/ETH** | **PASS** | **34 trades, all positive; +10.3%/yr over T-bills on deployed capital** |
| 9 | Funding carry | Hyperliquid BTC/ETH/SOL | FAIL | +1.5%/yr over T-bills (needed 3%); one trade carried it; no entries in 2026 |

Studies 1–2 (`fast_iter_carry_v1`), 8 (`basis_carry_v1`) and 9 (`hyperliquid_funding_carry_v1`) are included with
full code in `research/`.

## Lessons

1. **Most ideas fail, and that's the process working.** Eight of nine failed cheaply on historical data instead of
   expensively with real money.
2. **Easy carry gets competed away.** Funding carry was strong in 2024, then too thin to trade from 2025 on two venues.
3. **Locked-in beats hoped-for.** The one pass locks in its return at entry: a dated future converges to spot at expiry.
   Funding carry depends on funding staying high, which it didn't.
4. **Capital efficiency matters.** The same basis earned about 5.6% on notional but only 3% on capital when each unit
   needed 1.5 units of capital. Coin-margined (inverse) futures need about 1.0×.
5. **Predicting direction keeps failing.** Reversal and momentum edges on major coins vanished after costs.
6. **Positive per trade isn't enough.** Polymarket makers won on the average market but lost capital-weighted: a few
   big losses outweighed many small wins.
7. **A good strategy can sit idle.** The passing basis strategy only enters when the premium beats T-bills + 3%, which
   mostly happens in strong rallies. Waiting is part of the strategy.
8. **Testnets are imperfect.** Testnet order books are thin, and the matching engine sometimes rejects orders. Expect
   to explain every failure, and retry only where the rules allow it.
9. **Data sources move.** A government data URL changed and stopped the bot for 13 hours. Build fallbacks and alerts
   that reach a person.
