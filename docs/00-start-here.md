# 0. Start here: orientation and rules

This repo is a working toolkit for testing trading ideas honestly and running a bot safely once an idea has earned
it. Everything in it is real: the code that ran the tests, the rules written before each test, and the results,
including the failures.

This guide explains how to use the repo, what it will and won't do for you, and the safety rules that apply from day
one. It takes about 20 minutes to read.

> **Educational material, not financial advice.** Nothing here recommends a trade. The example bot runs on an
> exchange **testnet** (fake money) and refuses to connect to a live exchange.

## Lesson 1. The code is the course

Most trading courses explain an idea and show a chart. Here, every lesson points to code you can open, run and change.

- **Read the guide, then open the file it names.** Each guide in `docs/` lists the files it refers to at the top.
- **Run things yourself.** The tests run in seconds with no extra packages. If a guide shows a number, you can
  reproduce it.
- **Use an AI assistant to read along.** Paste a file into ChatGPT or Claude and ask "explain this line by line" or
  "what happens if the data has a gap here?". Module 09 (Academy members) shows the full workflow.
- **Keep your own copy.** Make your own repo from this template with the **Use this template** button at the top of
  the GitHub page. Your experiments then live in your copy, not here.

You don't need to be a programmer to start. You do need to be willing to run a command in a terminal and read what it
prints. Module 02 (setup) walks through that step by step.

**Try it now.** If you already have Python 3.11 or newer, run the tutorial's tests from the repo folder:

```bash
python3 -m unittest discover -s tutorial -t . -p "test_*.py"
```

`OK` at the end means everything works. If you don't have Python yet, that's what module 02 is for.

## Lesson 2. What we don't do

Being clear about this up front saves everyone time.

| We don't | Why |
| --- | --- |
| Sell signals or tell you what to trade | A signal you can't test is a guess. You'll learn to test ideas yourself. |
| Manage money or touch your accounts | You stay in control of every key and every dollar. |
| Promise returns | Eight of the nine ideas tested here failed. Anyone promising returns hasn't shown you their failures. |
| Show only winning backtests | Every test is published, pass or fail, with the rules written before the result. |
| Rush to real money | A passing backtest earns a testnet run, not a deposit. Module 07 covers the full ladder. |

What you **do** get: a process that stops you fooling yourself, real code you can reuse, and worked examples of
what failure and success actually look like.

## Lesson 3. Safety first

Three rules apply before you write a single line of strategy code.

**1. Risk only what you've decided you can lose.** Trading can lose more than you put in, especially with leverage.
The example bot has a hard loss cap in its code; you'll set your own before any real-money step.

**2. Secrets never leave your machine.** API keys, wallet keys, seed phrases and passwords:

- never go in Git, in a chat with an AI, in a screenshot or in a message to anyone, including us;
- live in an environment file readable only by you (`chmod 600`);
- are rotated immediately if they ever leak. Deleting the commit isn't enough.

**3. Keys get the least power they need.**

- **Trade-only:** no withdrawal or transfer permission.
- **IP allowlist:** only your server's address, where the exchange supports it.
- **Testnet keys for testnet,** and a separate account for real money.

Before you share or publish anything from your copy, run the secret scanner:

```bash
python3 tools/secret_scan.py .
```

It ends with `no matches` when it finds nothing. Full details: [docs/03-safety-and-secrets.md](03-safety-and-secrets.md).

## Lesson 4. How to read the repo

| Folder | What's in it | When you'll use it |
| --- | --- | --- |
| `tutorial/` | A complete first study: a BTC moving-average crossover that makes +25% a year and still **fails** | Modules 02–05: your first hands-on study |
| `docs/` | The guides, one per course module | Every module |
| `templates/` | Blank registration and result files | When you start your own idea (module 08) |
| `research/` | Three full studies: backtest code, data downloaders and tests | Modules 04–06: real examples to compare against |
| `research/studies/` | The rules each study committed before seeing data, and its result | Module 03: what good rules look like |
| `bots/basis-carry/` | The testnet bot built for the one idea that passed, with a kill switch and loss cap | Module 07 |
| `tools/` | The secret scanner | Before sharing anything |

**Which guide goes with which module:**

Modules 00 and 01 are free and live in this repo. Modules 02–09 are for [Academy members](https://www.learntousetime.com/algo); their guides are in a
private members' repo, and each course lesson links straight to its guide.

| Module | Where |
| --- | --- |
| 00 Orientation & rules | this file (free) |
| 01 How honest testing works | [01-research-process.md](01-research-process.md) (free) |
| 02–05 Setup, rules, backtest, scoring | Academy, built on the public [tutorial](../tutorial/README.md) |
| 06 Risk & position sizing | Academy |
| 07 From paper to a testnet bot | Academy, built on the public [bot](../bots/basis-carry/README.md) and [03-safety-and-secrets.md](03-safety-and-secrets.md) |
| 08 Test your own idea | Academy, built on the public [exercises](../tutorial/EXERCISES.md) and `templates/` |
| 09 AI-assisted coding | Academy |

**Suggested reading order for your first week:**

1. This file.
2. [01-research-process.md](01-research-process.md): why most backtests lie and the rules that stop it.
3. `tutorial/studies/ma-crossover-v1-registration.md`: real rules, written before any data was downloaded.
4. `tutorial/studies/ma-crossover-v1-result.md`: what those rules said once the data came in.
5. The tutorial itself, start to finish.

## Exercises

1. Open `tutorial/studies/ma-crossover-v1-registration.md`. Find the five pass rules. Which one would you have been
   most tempted to drop after seeing a +25% return?
2. Open `docs/04-case-studies.md`. Of the nine ideas, which one would you have bet on before seeing the results? Did
   it pass?
3. Run the secret scanner on the repo. Then make a test file with a fake key and run it again:
   ```bash
   printf 'api_secret = "%s"\n' abc123abc123abc123 > scan_test.py
   python3 tools/secret_scan.py .
   ```
   Delete `scan_test.py` afterwards.

<details>
<summary><strong>Show answers</strong> (try the exercises first)</summary>

1. Most people would drop rule 3 (maximum drawdown 25%) or rule 4 (the return must hold without the best trade).
   Those two are exactly the rules the strategy failed. That's why they're written down before the result.
2. There's no right answer, but notice how many plausible ideas failed. If you picked one of the failures, the process
   just saved you money.
3. The second scan lists `assigned_secret: 1` with your file and line, shows the value masked as `abc…(len 18)`, and
   ends with `REVIEW THE MATCHES ABOVE BEFORE SHARING`. The scanner never prints a full secret. It only checks files
   Git can see, so run it from inside the repo.

</details>
