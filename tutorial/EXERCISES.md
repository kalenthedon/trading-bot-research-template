# Exercises

Do these in order. Each one practises a part of the process, not just the code.

## 1. Predict, then check (15 minutes)
Before running anything, write down your guesses for the holdout's annualized return and worst drawdown in a file,
and commit it. Then compare with the result. How far off were you, and in which direction?

## 2. Find the timing rule (20 minutes)
In `ma_crossover_v1.py`, move step 4 (deciding the position from today's close) **above** step 1 (filling at the
open). Run the tests. Which test catches it, and why would that bug make the backtest look better than reality?
Put the code back afterwards.

## 3. Register a v2 (45 minutes)
Pick **one** change you think fixes the drawdown problem, for example:
- a 10% trailing stop;
- longer averages (50/200);
- only holding BTC when the price is also above its 200-day average.

Copy `../templates/registration.md` to `studies/ma-crossover-v2-registration.md`. Your problem: **2022–2025 is no
longer unseen**, because you've read v1's result. Choose a new holdout. Options include a different coin (ETH or
SOL: change the symbol in `download_data.py`'s URL and output file name), or a later period you wait for. Write down why your
choice is fair, and commit before running anything.

## 4. Add a cost you forgot (20 minutes)
Real exchanges charge more when you trade in a hurry, and fills can be worse during crashes. Add a rule to your v2
registration that makes slippage 3× larger on days when BTC moves more than 5%. What has to change in the code?

## 5. Explain the fail to a friend (10 minutes)
In three sentences, explain to someone who doesn't trade why a strategy that made +25% a year still failed. If you
can't do it simply, read the result file again.
