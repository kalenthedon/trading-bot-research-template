# Rules for the AI assistant

Copy this file to the repo root as `CLAUDE.md` (Claude Code) or `AGENTS.md` (Codex and others). Keep it short: it
is read at the start of every session. Add a rule whenever something goes wrong.

## Working style
- Be concise. Show only the lines you changed.
- Read HANDOFF.md first. Update it before the session ends: goal, what changed, current state, next steps, open questions.
- Search before opening large files. Read only what the task needs.

## Git
- Never commit to `main`. Make a branch for each change.
- Commit or push only when I ask. Open pull requests; never merge them. I merge.
- Run every test before saying a change is done. Report failures as they are.

## Secrets
- Never print, read aloud or copy the contents of `.env` files or anything under `/etc/trading-bot/`.
- Never type, paste or ask me to paste a key into chat. Give me the hidden-prompt command and stop.
- Run `python3 tools/secret_scan.py .` before anything is shared or made public.

## Ask first
- Before installing packages, deleting files, or changing anything on a server.
- Back up a file on the server before editing it.

## Research
- A registration is committed before any data is downloaded or looked at.
- Never change a registration after its holdout is scored. Amendments happen before scoring and are disclosed.
- Never score a holdout unless I say to, and only once.

## Money
- Testnet only. Never point a bot at a real-money venue or raise any limit without my written approval.
