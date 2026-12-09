# 5. AI-assisted coding: how this repo was built

This repo was built by one person working with an AI coding assistant. This guide is the exact setup: the folders, the
GitHub routine, the commands, how secrets stay out of the AI's reach, the rules file that keeps the assistant careful,
and the handoff doc that lets every session pick up where the last one stopped.

Everything here works with any assistant that can read your files and run commands (Claude Code, Codex, Cursor and
others). Where a file name is tool-specific, the alternative is noted.

Replace anything in `ALL_CAPS` (such as `YOUR_GITHUB_NAME` or `YOUR_SERVER_IP`) with your own value.

## Lesson 1. The folder structure

```text
trading-bot-research-template/
├── README.md              start here: what the repo is and how to run it
├── HANDOFF.md             (you add this) where the work stands right now: see lesson 6
├── CLAUDE.md / AGENTS.md  (you add this) standing rules for the AI: see lesson 5
├── .env.example           names of the secrets the bot needs, with empty values
├── .gitignore             keeps secrets, data and logs out of Git
├── .github/workflows/     tests that run on GitHub after every push
├── docs/                  the process: research rules, the ladder, safety, case studies, this guide
├── templates/             blank forms: registration, result, AI rules, handoff
├── tutorial/              your first study, step by step
├── research/              real studies: code, tests, and write-ups in research/studies/
├── bots/basis-carry/      a testnet bot: src/ code, tests/, ops/systemd/ schedules
├── tools/                 helpers, such as the secret scanner
└── data/                  downloaded market data (ignored by Git, except the small tutorial set)
```

Why it's laid out this way:

- **Rules live apart from code.** A study's registration (`*-registration.md`) is written and committed before its code
  runs. Keeping it as its own file makes the commit date easy to point at.
- **Every piece of code has a test file next to it** (`test_*.py`). The AI writes tests first, on made-up numbers, so
  you can check its logic before any real data is involved.
- **Nothing private is in the tree.** Secrets live in an env file on the machine that runs the bot; data and logs are
  ignored. The repo can be shared without cleaning it first.
- **One folder per bot,** each with its own `src/`, `tests/`, `ops/` and README, so a bot can be copied to a server on
  its own.

## Lesson 2. Connecting to GitHub

GitHub is the backup, the timestamp for your registrations, and the place your tests run automatically.

**One-time setup** (macOS shown; on Windows use `winget install --id Git.Git` and `winget install --id GitHub.cli`):

```bash
xcode-select --install
```

```bash
brew install gh
```

```bash
gh auth login
```

**Make your own private copy of this repo and download it:**

```bash
gh repo create my-bot-research --private --template YOUR_GITHUB_NAME/trading-bot-research-template --clone
```

```bash
cd my-bot-research
```

(`--template` works when the source repo is marked as a template in its GitHub settings. Otherwise use
`gh repo fork`, which makes a public copy if the source is public.)

**The routine for every change.** Never work directly on `main`. Each change gets its own branch, a pull request, and
a green test run before it is merged:

1. Make a branch named for the change, such as `research/my-idea-v1` or `fix/data-download`.
2. Commit small steps with clear messages.
3. Push and open a pull request. GitHub runs the tests in `.github/workflows/tests.yml`.
4. You read the change and merge it yourself. The AI prepares the pull request; you decide.

On a free plan GitHub may not let you lock `main` on a private repo, so treat "never push to main" as a habit, and
put it in your AI rules file.

## Lesson 3. Copy-and-paste commands

**Start of a session:**

```bash
git switch main && git pull
```

```bash
git status -sb
```

**Start a change:**

```bash
git switch -c research/my-idea-v1
```

**Run every test** (the same runs GitHub does):

```bash
python3 -m unittest discover -s research -t . -p "test_*.py"
```

```bash
python3 -m unittest discover -s tutorial -t . -p "test_*.py"
```

```bash
python3 -m unittest discover -s tools -t . -p "test_*.py"
```

```bash
cd bots/basis-carry && PYTHONPATH=src:../.. python3 -m unittest discover -s tests && cd ../..
```

**Save and share a change:**

```bash
git add -A && git status -sb
```

```bash
git commit -m "Register my-idea v1: rules before data"
```

```bash
git push -u origin HEAD
```

```bash
gh pr create --fill
```

```bash
gh pr checks --watch
```

**Merge (you, after reading it):**

```bash
gh pr merge --squash --delete-branch
```

**Check a bot on your server:**

```bash
ssh -i ~/.ssh/YOUR_KEY YOUR_USER@YOUR_SERVER_IP
```

```bash
systemctl list-timers 'basis-carry*'
```

```bash
journalctl -u basis-carry.service -n 50 --no-pager
```

**Check for secrets before you share anything** (lesson 4):

```bash
python3 tools/secret_scan.py .
```

## Lesson 4. Keeping secrets safe

The AI never needs to see a secret, so never show it one.

- **Secrets live in one env file per machine,** never in code, chat or Git. `.env.example` lists the names with empty
  values; the real file is ignored by `.gitignore`. For local work:

  ```bash
  cp .env.example .env && chmod 600 .env
  ```

  Then fill it in yourself in a text editor, not through the AI.

- **Type keys into a hidden prompt** so they don't land in shell history or on screen. On the server:

  ```bash
  sudo install -d -m 700 /etc/trading-bot && (umask 077; read -rp "Client ID: " id; read -rsp "Client secret: " s; echo; printf "DERIBIT_CLIENT_ID=%s\nDERIBIT_CLIENT_SECRET=%s\n" "$id" "$s" | sudo tee /etc/trading-bot/basis-carry.env >/dev/null)
  ```

  When the AI needs a key entered, it gives you this command and stops. You run it.

- **Keys get the least power:** trade-only, no withdrawals, an IP allowlist, testnet keys for testnet. See
  `docs/03-safety-and-secrets.md`.
- **Scan before you share.** `tools/secret_scan.py` checks every file Git would publish for keys, tokens, private
  keys, IP addresses and email addresses. It prints only a masked preview (`AKI…(len 20)`), so running it never
  exposes the secret it finds. It exits with code 1 when it finds anything.
- **If a secret leaks, rotate it first.** Create a new key and delete the old one at the exchange. Removing the commit
  comes second, because copies of it may already exist.

## Lesson 5. The AI rules file

Most assistants read a standing-instructions file at the start of every session: `CLAUDE.md` for Claude Code,
`AGENTS.md` for Codex and several others. Put one in the repo root, and keep a short personal one too (for Claude Code,
`~/.claude/CLAUDE.md`).

Start from [`templates/AI-RULES.md`](../templates/AI-RULES.md). Copy it under the name your tool expects:

```bash
cp templates/AI-RULES.md CLAUDE.md
```

What makes the rules work:

- **Keep it short.** It is loaded every session; long files get skimmed. One line per rule.
- **Write rules for the mistakes that cost the most:** printing secrets, deleting files, pushing to `main`,
  re-scoring a holdout, touching real-money settings.
- **Add a rule each time something goes wrong,** so it doesn't happen twice.

## Lesson 6. Handoff docs

An AI session forgets everything when it ends. `HANDOFF.md` is its memory, and yours. Every session starts by reading
it and ends by updating it.

Start from [`templates/HANDOFF.md`](../templates/HANDOFF.md):

```bash
cp templates/HANDOFF.md HANDOFF.md
```

Each entry has the same five parts: **goal, what changed, current state, next steps, open questions.** Add a dated
entry at the end of each working session, and commit it with the work.

Habits that keep it useful:

- **"Current state" says how you know.** "Bot running" is a guess; "timer active, last cycle 12:15 UTC, flat" is a
  check.
- **Record decisions with their reason,** so a later session doesn't undo them.
- **Open questions are for you,** the owner: things the AI must not decide alone.

## Lesson 7. Prompts we use

Copy these and fill in the brackets.

**Register a study (before any data):**

> Read docs/01-research-process.md and templates/registration.md. Draft a registration for this idea: [idea, market,
> timeframe]. Pick a design period and a holdout, base and 2× costs, a benchmark, and pass rules. Do not download or
> look at any data. Save it as research/studies/[name]-v1-registration.md on a new branch and stop for my review.

**Build the backtest test-first:**

> Using the approved registration in [file], write the unit tests first on made-up prices, covering entry, exit,
> costs and the edge cases. Then write the backtest until the tests pass. Don't run it on real data yet.

**Review a change:**

> Review the diff on this branch for bugs: look-ahead (using data before it would be known), off-by-one dates, costs
> left out, and anything that would behave differently on the server. List problems by severity; don't fix them yet.

**Fix an outage:**

> The [bot] stopped at [time]. Check the server logs read-only, find the cause, and propose the smallest fix with a
> test that reproduces it. Back up any file before changing it on the server, and don't print env files.

**End the session:**

> Update HANDOFF.md: goal, what changed, current state (with how you verified it), next steps, open questions.
> Commit it on this branch.

## Lesson 8. Where the AI must not decide

The AI drafts, codes, tests and checks. Some decisions stay yours, and the rules file says so:

| Decision | Why it stays with you |
| --- | --- |
| Scoring a holdout | It can only be done once. You say when. |
| Changing rules after seeing data | That is exactly what pre-registration prevents. Amendments are made before scoring, and disclosed. |
| Typing credentials | The AI never needs to see them (lesson 4). |
| Merging to `main` | You read what you are accepting. |
| Deleting files or data | Hard to undo. |
| Moving to real money | Only with a passed test, the ladder's gates, and your written approval. |
