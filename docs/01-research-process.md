# 1. The research process

The goal is simple: **find out whether an idea makes money after costs, without fooling yourself.**

Backtests lie in predictable ways. You try many settings and keep the best one. You peek at the test period while
building. You assume cheap fills. You compare against zero instead of against the safe alternative. Each rule below
blocks one of those.

## 1. Register before you look

Write a registration file (copy `templates/registration.md`) that fixes:

- **The idea and why it should work.** A mechanism, not a pattern you noticed.
- **Data:** sources, symbols, and how gaps are handled.
- **Periods:** a design period and a later holdout period.
- **Exact rules:** entry, exit, sizing, and what happens at the period end.
- **Costs:** fees and slippage per fill, then the 2× stress figure used for decisions.
- **Pass rules:** numbered, all of which must hold.
- **Outcomes:** what a pass leads to, and what a fail closes.

Commit it before downloading or opening the holdout data. The commit timestamp is your proof.

**Allowed before registering:** availability checks, such as "does this API have history back to 2023?" or "how many
rows are there?". **Not allowed:** looking at prices, returns or anything that could hint at the answer.

## 2. Design period: a code check, nothing more

Run the backtest on the early period to catch bugs: wrong fills, timing errors, broken hedges. You will see results.
**You may not change any rule because of them.** If a result looks bad, that's information, not a reason to tune.

## 3. Holdout: scored once

Run the holdout exactly once with the committed code. Whatever comes out is the answer. If you change the rules and
re-run, you've turned the holdout into a second design period, and you need new unseen data for a real test.

## 4. Costs at 2×

Use your best estimate of fees and slippage, then **double it** for every decision. Real fills are worse than
backtest fills, especially at small size and in fast markets. Report 1× results for information only.

## 5. Beat the right benchmark

Compare against **T-bills** (the U.S. Treasury 13-week bill yield), not against zero. If an idea earns 4% while T-bills
pay 4.3%, it lost. Add a margin for extra risk: the examples here require **3% a year above T-bills** on the capital
actually deployed, to pay for exchange, smart-contract and execution risk.

## 6. Guard against one lucky trade

A strategy that passes only because of its single best trade is not reliable. Include a rule like "the return rule
still holds with the best trade removed".

## 7. Amendments and disclosures

Sometimes unit tests or the design check reveal a genuine flaw in the **rules** (not the results). Then:

- Write a dated **amendment** in the registration: the problem, the change, and what stays unchanged.
- Commit it **before** any holdout run.
- Disclose anything you saw early, even small things.

Real example (`hyperliquid_funding_carry_v1`, amendment 1): synthetic tests showed the entry rule could fire while the
exit rule was already true, churning a round trip every two hours. The fix was committed before any real data ran.

## 8. When it fails

Most ideas fail. That is the process working. Write the result anyway, close the idea, and record what you learned. A
changed idea is a **new registration** with new unseen data, never a re-run.
