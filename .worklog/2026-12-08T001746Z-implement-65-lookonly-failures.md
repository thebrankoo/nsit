# Implement #65: look-only failures are not kept

## Their words

/implement 65 (the `/implement` skill: "Read CLAUDE.md, then implement the plan from your last response", with argument 65)

## What I did

The conversation had been cleared, so there was no earlier plan to follow. I took the plan from the agent brief posted on issue #65. I made the branch `feature/65-lookonly-failures-not-kept` off `main`. In `solution/lib/nsit/failures.py` I added one shared `only_looks(command)` check on the main part of a command. `record` now keeps nothing for a look-only command, and `similar` uses the same check. `first_error_line` now returns only a line that reads like an error and otherwise returns an empty string. A kept failure with no error line keeps its "Exit code N" status line, or "Command failed" if there is none. I added `tests/test_lookonly_failures.py`. In `tests/test_compound_failures.py` I changed one existing test from `cat > log <<EOF` to `tee log <<EOF`, because `cat` now counts as look-only. I ran the whole suite (702 tests, all passed) and `./check` (no FAIL; 2 WARN that were there before). I committed on the branch. I did not review or merge it.

## Files changed

solution/lib/nsit/failures.py, tests/test_lookonly_failures.py, tests/test_compound_failures.py, this entry

## Where it stands

Implemented and committed on `feature/65-lookonly-failures-not-kept`; tests and `./check` are green. Not reviewed, not merged and #65 is not closed. Those steps are next.
