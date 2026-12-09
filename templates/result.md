# <Idea name> v1: holdout result (<period>), scored once on <date>

Rules: `<idea>-v1-registration.md` (commit `<hash>`; amendments at `<hash>`). Code at commit `<hash>`.
Full output: `results/<idea>_v1_holdout.json`.

## Decision: PASS / FAIL

| Rule (2× costs) | Result | Needed | |
|---|---|---|---|
| 1. Activity | | | ✓/✗ |
| 2. Beats T-bills | | | ✓/✗ |
| 3. Consistency | | | ✓/✗ |
| 4. Risk | | | ✓/✗ |
| 5. Not one trade | | | ✓/✗ |

At base (1×) costs, for information only: ...

## What we learned
- The main reason it passed or failed.
- What surprised you.
- What this rules out for future ideas.

## Interpretations and disclosures
- Any ambiguity in the rules, and how the code resolved it (decided before the run).
- Anything seen early.

## Next
- Pass: rung 1 (testnet).
- Fail: closed. What, if anything, deserves a new registration.
