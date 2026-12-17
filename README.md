# Trading Bot Research Template

A working template for testing trading ideas **honestly** before any money is at risk, and for running a bot safely
once an idea has earned it.

Most trading content shows winning backtests. This repo shows the process that stops you fooling yourself, with real
examples: **nine pre-registered tests, eight failures, one pass**, and the testnet bot built for the one that passed.

> **Educational material, not financial advice.** Nothing here recommends a trade. The example bot runs on an
> exchange **testnet** (fake money) and refuses to connect to a live exchange. Trading real money is risky, and it is
> your responsibility to check that a venue is legal where you live.

## New here? Start here

Read [docs/00-start-here.md](docs/00-start-here.md) first (about 20 minutes): how to use the repo, what it won't do
for you, and the safety rules. Then [docs/01-research-process.md](docs/01-research-process.md) explains why most
backtests lie and the process that stops them.

### Then the tutorial

[`tutorial/`](tutorial/README.md) walks you through a complete first study in an afternoon: a BTC moving-average
crossover that returns +25% a year and still **fails** its pre-registered rules. About 1 MB of data, no extra
packages.

## The process in one page

1. **Write the rules down first.** Before looking at the data, write the exact entry, exit, costs, test periods and
   pass rules in a registration file, and commit it. The commit time proves the rules came first.
2. **Split the data.** An early **design** period is used only to check the code works. A later **holdout** period
   is scored **once**. If you re-run the holdout with new numbers, it is no longer a test.
3. **Double the costs.** Every decision uses 2× your best estimate of fees and slippage.
4. **Beat the boring alternative.** An idea must beat T-bills by a margin that pays for its extra risk.
5. **Disclose everything.** Any rule change before scoring is a dated amendment. Anything you saw early is written
   down.
6. **Climb the ladder.** A pass earns testnet, then tiny real size, then more, with hard limits enforced in code.

Details: [docs/01-research-process.md](docs/01-research-process.md). The full ladder, risk and sizing, and the AI
workflow are taught in the [Learn To Use Time Academy](https://www.learntousetime.com/algo).

## What's inside

| Path | What it is |
|---|---|
| `tutorial/` | A step-by-step first study with exercises (start here) |
| `docs/` | Start here (orientation and safety), the research process, safety and secrets, and the case studies |
| `templates/` | Blank registration and result files to copy |
| `research/` | Three worked studies with their backtest code, data downloaders and tests |
| `research/studies/` | The original registration and result write-ups for those studies |
| `bots/basis-carry/` | A testnet-only two-leg bot with a kill switch, loss cap and stale-data stop |
| `tools/` | A secret scanner to run before you share anything |

### The worked studies

| Study | Idea | Result |
|---|---|---|
| `fast_iter_carry_v1` | Funding carry and quarterly basis on Binance | **FAIL**: below T-bills after costs |
| `basis_carry_v1` | Cash-and-carry with dated futures held to expiry (Deribit) | **PASS**: +10.3%/yr over T-bills on deployed capital |
| `hyperliquid_funding_carry_v1` | Funding carry on Hyperliquid | **FAIL**: +1.5%/yr over T-bills, needed 3% |

[docs/04-case-studies.md](docs/04-case-studies.md) covers all nine tests and what each one taught.

## Quick start

Needs Python 3.11 or newer. No packages beyond the standard library.

```bash
python3 -m unittest discover -s research -t . -p "test_*.py"
```

```bash
python3 -m unittest discover -s tutorial -t . -p "test_*.py"
```

```bash
cd bots/basis-carry && PYTHONPATH=src:../.. python3 -m unittest discover -s tests
```

To reproduce a study, download its free public data into `data/` (ignored by Git), then run the design check and
the holdout:

```bash
python3 -m research.fast_iter_download_crypto_v1
```

```bash
python3 -m research.hyperliquid_funding_carry_v1 --period design
```

The downloads are large (several GB for the Binance archives). Each downloader writes a `manifest.json` with SHA-256
hashes so you can prove the data didn't change.

## Start your own study

1. Copy `templates/registration.md` to `research/studies/<your-idea>-v1-registration.md`.
2. Fill it in **before** you download or look at the data you will score. Commit it.
3. Write the backtest and unit tests on synthetic data. If the tests reveal a problem in the rules, write a dated
   amendment and commit it before any real-data run.
4. Run the design period. Fix code bugs only; never change a rule because of design results.
5. Score the holdout once. Write the result with `templates/result.md`, pass or fail.

## Safety

- Never commit API keys, wallet keys or `.env` files. See [docs/03-safety-and-secrets.md](docs/03-safety-and-secrets.md).
- Run `python3 tools/secret_scan.py .` before sharing or publishing.
- Sizing, liquidation, the bot's hard limits and the AI workflow are covered in the [Academy](https://www.learntousetime.com/algo).
- Use trade-only API keys with no withdrawal permission.
- The example bot's client refuses any URL except the exchange testnet.

## License

MIT. See [LICENSE](LICENSE). The software is provided as is, without warranty; see the disclaimer above.
