# Your first study: a walkthrough

In about an afternoon you will test a classic trading rule the honest way: register it, write the backtest and its
tests, check the code on old data, then score it **once** on data the rules never saw.

The example is a **BTC moving-average crossover**: hold BTC when the 20-day average price is above the 100-day
average, otherwise hold cash. It's simple, famous, and a good lesson in why a great-looking number can still fail.

You need Python 3.11 or newer and no extra packages. The data is about 1 MB.

---

## Step 1. Write the rules before you look

Read [`studies/ma-crossover-v1-registration.md`](studies/ma-crossover-v1-registration.md). Notice what it fixes
**before any data exists on disk**:

- the exact signal, when it's checked, and the price you trade at (the next day's open, so the backtest can't peek);
- costs, then **doubled** for every decision;
- two periods: **design** (2018–2021) for checking the code, **holdout** (2022–2025) for the real test;
- five numbered pass rules, all of which must hold;
- a "prior exposure" section admitting what the author already knew.

It was committed to Git before the download. The commit time is the proof.

> **Your turn:** what would you add to the pass rules? Write it down now, before you see any results.

## Step 2. Write the backtest and test it on made-up prices

Open [`ma_crossover_v1.py`](ma_crossover_v1.py). The daily loop does four things in order:

1. fill yesterday's signal at today's **open**;
2. pay interest on cash;
3. record the account value at today's close;
4. use today's close to decide tomorrow's position.

That order is what stops the backtest from trading on information it wouldn't have had.

Now run the tests. They use invented prices where you can work out the right answer by hand:

```bash
python3 -m unittest tutorial.test_ma_crossover_v1
```

One test, `test_signal_uses_only_past_closes`, checks that a price jump can't be bought before it happens. When this
tutorial was written, another test failed at first because the hand calculation assumed the wrong fill day. The code
was right and the test was fixed. **That's what tests are for: they make you think precisely about timing.**

## Step 3. Download the data

```bash
python3 -m tutorial.download_data
```

This fetches 101 monthly files of BTC daily prices from Binance's public archive and checks each against the
checksum Binance publishes. It also fetches U.S. Treasury bill rates. Everything lands in `data/tutorial/` (ignored by
Git) with a `manifest.json` of SHA-256 hashes.

## Step 4. Design period: check the code, change nothing

```bash
python3 -m tutorial.ma_crossover_v1 --period design
```

Look for **mechanical** problems only:

- Are trades happening on sensible dates?
- Is the first trade the day *after* a signal?
- Are any holding periods impossible (zero days, negative prices)?

You'll see returns too. **You are not allowed to change a rule because of them.** If you do, the design period stops
being a code check and becomes tuning.

## Step 5. Score the holdout once

```bash
python3 -m tutorial.ma_crossover_v1 --period holdout
```

Run it once. Whatever it says is the answer.

## Step 6. Write up the result

Read [`studies/ma-crossover-v1-result.md`](studies/ma-crossover-v1-result.md). The short version:

| | Result | Needed |
|---|---|---|
| Annualized return (2× costs) | **+25.1%** | ≥ 7.2% ✓ |
| Max drawdown | **40.3%** | ≤ 25% ✗ |
| Return without the best trade | **+2.5%** | ≥ 7.2% ✗ |

**It fails.** One trade (Oct 2023 to May 2024, +122%) made almost all the money, and the account still fell 40% at its
worst. Without the rules written down first, "+25% a year" would have been very easy to believe.

## What next

- Try the [exercises](EXERCISES.md).
- Read [`../docs/01-research-process.md`](../docs/01-research-process.md) for the full process.
- See [`../docs/04-case-studies.md`](../docs/04-case-studies.md) for nine real tests, including the one that passed.
