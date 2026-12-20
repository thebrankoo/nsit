## Their words

(answer to my question about acceptance criterion 3) Fix FAILs in this flight

## What I did

- I widened cell C4 to fix the two `hooks_contract` FAILs that also fail on `main`, and sent a second worker bee. It reported fixing both. Command-scoped lessons are no longer always-on, so their first-command reminder shows. A retraction is not scored as a repeat. It reported `hooks_contract` exit 0 (46/46, max 0.53 s) and 791 unit tests passing.
- A guard bee confirmed the unit tests (exit 0). An inspector bee capped C4: the README and ADR 0003/0006 already match the new always-on rule. I committed C4 on `hive/GH-76`.
- A guard bee re-ran `./check` after C4: exit 0, with 1 warning about home-folder paths in older work-log entries.
- A grader bee rated the change RISK: MEDIUM: the new deny path on every Bash command, the always-on reversal, and the heuristics.
- I wrote the harvest report in the flight folder. I asked whether to push and open a PR, or merge locally.

## Files changed

- `solution/lib/nsit/enforce.py`, `lesson.py`, `patterns.py`, `tests/test_acceptance.py`, `tests/test_escalate_and_block.py`, `tests/test_hooks.py`, `tests/test_subagent_start.py`, `tests/ACCEPTANCE.md`, `README.md`, `GLOSSARY.md` (C4, committed on `hive/GH-76`), `.worklog/` (this entry)

## Where it stands

Done on the comb branch and waiting for them: push and open a PR, or merge into `main` and close #76.
