# Fast-iteration carry v1: holdout result (2024-01 to 2026-10), scored once on 2026-11-22

Code at commit `4be6c26`; rules in `fast-iter-carry-v1-registration.md` (with amendments 1–2, both made before this
run). Full output: `results/fast-iter-carry-v1-holdout.json`.

## Decision: both ideas FAIL and are closed

| 2× costs | Annualized | T-bill hurdle | Quarters + (≥7) | Max DD (≤10%) | Liquidations (0) | Activity | Result |
|---|---|---|---|---|---|---|---|
| A funding carry | +3.48% | 4.39% ✗ | 5/11 ✗ | 0.52% ✓ | 3 ✗ | 6 trades ✓ | **FAIL** |
| B basis to expiry | +2.99% | 4.39% ✗ | 8/11 ✓ | 1.57% ✓ | 4 ✗ | 18 positions ✓ | **FAIL** |

Even at base (1×) costs, neither beats T-bills: A +3.67%, B +3.80%.

## What we learned
- **The carry premium has largely been competed away.** A earned about 12–14% per sleeve in 2024, then funding stayed
  too low to re-enter from March 2025 onward. It was **flat for six straight quarters** (2025Q2–2026Q3).
- **B's basis is real but thin.** The average entry basis was 2.24% per quarter; after 0.76% stressed costs, about 1.4%
  per quarter remained. That is about 3% a year on capital, below T-bills, while taking exchange and margin risk.
- **Hedging works and drawdowns are small** (≤1.6%). The failure is too little return, not too much risk.
- **Liquidations** (3 in A, 4 in B) come from the registered fixed-quantity, never-rebalanced short in the 2024 rally.
  A rebalancing version would fix rule 4 but not the return shortfall, so it isn't worth a v2.
- **Capital efficiency** (1.5× notional) matters. Portfolio margin at about 1.1× would lift B to roughly T-bill level,
  which is still no reason to hold exchange risk instead of T-bills.

## Next (per the sprint plan)
Carry is closed for this cost level. Plan week 2 says: try Idea C on the same free data (liquidation-driven reversal:
Binance aggTrades plus Deribit liquidation flags). It is a different mechanism (paying for liquidity, not carry), so
it needs its own registration before any data is examined. If C fails, move to Polymarket (maker/taker) in the same
sprint format.
