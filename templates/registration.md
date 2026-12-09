# <Idea name> v1: registration (written before any holdout data was examined)

Commit this file before downloading or opening the data you will score. The commit time is the registration time.

## Why this should work
- The mechanism: who pays you, and why they keep paying.
- What earlier tests showed, and what this one asks.

## Prior exposure (disclosed)
- Anything you have already seen of this data, even briefly.
- Availability checks made before writing this file (dates and row counts only, no values).

## Data
- Sources (URLs), symbols, bar size.
- Gap handling.
- Where it is stored, and that a `manifest.json` records SHA-256 hashes.

## Periods
- **Design:** <start> to <end>. Code check only. No rule may change because of design results.
- **Holdout:** <start> to <end>. Scored **once**.

## Rules
- **Position:** what is bought and sold, and how size is set.
- **Signal:** the exact formula, and when it is evaluated.
- **Enter:** the exact condition.
- **Exit:** the exact condition, including the period end.
- **Fills:** which price (for example, the next bar's open).
- **Risk rules:** stops, rebalancing, liquidation checks.

## Costs
- Fees and slippage per fill, per leg.
- **Base round trip:** <x>%. **Decisions use the 2× stress:** <2x>%.

## Pass rules (holdout, 2× costs; all must hold)
1. **Activity:** at least <n> trades.
2. **Beats T-bills:** <the exact measure> is at least <margin> above the T-bill rate.
3. **Consistency:** positive in at least <k> of <m> periods.
4. **Risk:** max drawdown ≤ <d>%, and zero liquidations.
5. **Not one trade:** rule 2 still holds with the single best trade removed.

Base-cost (1×) results are reported for information only.

## Outcomes
- **Pass:** the next rung (testnet), under the paper → live ladder.
- **Fail:** the idea is closed. A changed idea needs a new registration and unseen data.
- **Code bugs** found after scoring may be fixed only if the fix changes no rule above.

## Amendments
_None yet. Each amendment is dated, states the problem, the change and what is unchanged, and is committed before
any holdout run._
