# 1. How honest testing works (the research process)

The goal is simple: **find out whether an idea makes money after costs, without fooling yourself.**

This guide has four lessons: why most results fall apart, the rules that stop it, what nine real tests showed, and
what a pass does and doesn't mean. It takes about 30 minutes to read.

Files referred to below: `templates/registration.md`, the tutorial study in `tutorial/studies/`, the three studies in
`research/studies/`, and [04-case-studies.md](04-case-studies.md).

## Lesson 1. Why most trading-bot results fall apart

A backtest runs a strategy's rules on past prices. It's the right first step, and it lies in predictable ways.

| How backtests lie | What it looks like | The rule that stops it |
| --- | --- | --- |
| **Trying many settings and keeping the best** | "I tested 200 moving-average pairs and 30/150 made 60% a year." One of 200 will look great by luck alone. | Write the rules first (rule 1) |
| **Peeking at the test period** | Building and checking on the same years, then calling it a test. | Score a separate holdout once (rules 2–3) |
| **Assuming cheap fills** | Zero fees, fills at the exact signal price, no slippage. | Double the costs (rule 4) |
| **Comparing against zero** | "It made 4% a year." Treasury bills paid about the same with no risk. | Beat T-bills plus a margin (rule 5) |
| **One lucky trade** | A great average that comes almost entirely from one rally. | Test without the best trade (rule 6) |

None of these needs bad intent. They happen to careful people, because every choice made after seeing results bends
the test a little towards the answer you hoped for.

**A real example from this repo.** The tutorial tests a classic BTC moving-average crossover (20-day over 100-day)
on 2022–2025. It returned **+25% a year**, beating buy-and-hold. It still **failed**:

- It lost **40%** at its worst, against a 25% limit written before the test.
- Without its single best trade, it earned **2.5% a year**, less than T-bills.

Seen without rules written in advance, "+25% a year" is very easy to explain away. Written down first, the answer is
clear. Full write-up: `tutorial/studies/ma-crossover-v1-result.md`.

## Lesson 2. The rules

### Rule 1. Register before you look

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

### Rule 2. Design period: a code check, nothing more

Run the backtest on the early period to catch bugs: wrong fills, timing errors, broken hedges. You will see results.
**You may not change any rule because of them.** If a result looks bad, that's information, not a reason to tune.

### Rule 3. Holdout: scored once

Run the holdout exactly once with the committed code. Whatever comes out is the answer. If you change the rules and
re-run, you've turned the holdout into a second design period, and you need new unseen data for a real test.

### Rule 4. Costs at 2×

Use your best estimate of fees and slippage, then **double it** for every decision. Real fills are worse than
backtest fills, especially at small size and in fast markets. Report 1× results for information only.

### Rule 5. Beat the right benchmark

Compare against **T-bills** (the U.S. Treasury 13-week bill yield), not against zero. If an idea earns 4% while T-bills
pay 4.3%, it lost. Add a margin for extra risk: the examples here require **3% a year above T-bills** on the capital
actually deployed, to pay for exchange, smart-contract and execution risk.

### Rule 6. Guard against one lucky trade

A strategy that passes only because of its single best trade is not reliable. Include a rule like "the return rule
still holds with the best trade removed".

### Rule 7. Amendments and disclosures

Sometimes unit tests or the design check reveal a genuine flaw in the **rules** (not the results). Then:

- Write a dated **amendment** in the registration: the problem, the change, and what stays unchanged.
- Commit it **before** any holdout run.
- Disclose anything you saw early, even small things.

Real example (`hyperliquid_funding_carry_v1`, amendment 1): synthetic tests showed the entry rule could fire while the
exit rule was already true, churning a round trip every two hours. The fix was committed before any real data ran.

### Rule 8. When it fails

Most ideas fail. That is the process working. Write the result anyway, close the idea, and record what you learned. A
changed idea is a **new registration** with new unseen data, never a re-run.

## Lesson 3. Case studies: nine real tests

Every idea below was registered before its data was scored. Eight failed.

| Idea | Result | Why it failed |
| --- | --- | --- |
| Funding carry on Binance | FAIL | Made money, but less than T-bills (rule 5) |
| Quarterly basis on Binance | FAIL | Capital tied up as margin halved the return; liquidations (rule 5) |
| Liquidation reversal | FAIL | No edge left after costs (rule 4) |
| Polymarket market making, v1 and v2 | FAIL | Won on the average market but lost on capital; v2 lost on unseen markets (rules 3, 5) |
| Funding rotation across 921 perps | FAIL | Below T-bills, with liquidations and a negative 2025 (rule 5) |
| Copying memecoin creators' track records | FAIL | Lost 20% per trade (rules 4–5) |
| **Cash-and-carry with dated futures (Deribit)** | **PASS** | All five pass rules held |
| Funding carry on Hyperliquid | FAIL | Positive, but under the 3% margin; one trade carried it (rules 5–6) |

Three patterns stand out:

1. **Beating zero is easy; beating T-bills isn't.** Several ideas made money and still lost to the safe alternative.
2. **Easy edges get competed away.** Funding carry was strong in 2024 and too thin to trade from 2025.
3. **The pass locks in its return at entry.** A dated future converges to spot at expiry, so the trade knows its
   yield the day it opens. The failures mostly depended on something continuing, such as funding staying high or a
   price reversing.

Full table, numbers and lessons: [04-case-studies.md](04-case-studies.md). Three of the studies come with full code in
`research/`.

## Lesson 4. What "passed" does and doesn't mean

The cash-and-carry study passed all five rules on its holdout: 34 trades, all positive, **+10.3% a year over T-bills**
on the capital it actually used, and no liquidations.

**What the pass means:**

- The idea worked on data it wasn't built on, at double the expected costs, against the safe alternative.
- It has earned the **next step**: a bot on an exchange testnet, with fake money, to prove the orders and safety
  limits work. Module 07 (Academy) walks through each rung of that ladder.

**What it doesn't mean:**

- **It isn't proof of future profit.** Markets change. Two other carry ideas that looked similar went from strong to
  untradeable within a year.
- **It isn't permission to trade real money.** Real money comes only after testnet, then tiny size, each with written
  exit criteria and hard limits in code.
- **It doesn't mean the trade is always on.** This strategy only enters when the premium beats T-bills plus 3%. For
  long stretches it sits idle, and that's part of the strategy.
- **It has known limits, written down.** The study's own result file discloses that its holdout covers the same years
  as its design period, on a different exchange. The testnet run is the forward test.

A pass earns more testing. Nothing more.

## Exercises

1. A friend says: "My bot made 18% last year." Using lesson 1, write down three questions you'd ask before believing
   it means anything.
2. You test an idea and its holdout fails rule 6 (it relies on its best trade). You realise a stop-loss would have
   helped. What do you do?
3. An idea returns 5.5% a year on its deployed capital, at 2× costs, while T-bills pay 4.2%. Does it pass the rule
   used in this repo?

<details>
<summary><strong>Show answers</strong> (try the exercises first)</summary>

1. Any three of: were the rules written before the test? Was it tested on data it wasn't built on? What costs did it
   assume? How does it compare with T-bills? How much came from the best trade? What was the worst drawdown?
2. Record the fail and close this version. A stop-loss is a new idea: write a `v2` registration and test it on data
   you haven't seen (rule 8). Re-running the same holdout with a stop-loss added turns the holdout into a design
   period.
3. No. The hurdle is T-bills plus 3%: 4.2% + 3% = 7.2%. At 5.5% it beats T-bills but not the margin for its extra risk.

</details>
