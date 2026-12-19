# Buzz #74: C2 worker done, guard running

## Their words

(no new message from the person since the last entry)

## What I did

- The C2 worker bee (haiku, medium, attempt 1) reported STATUS: DONE. It told me `candidates()` now flags a rival-tool conflict in overlapping scopes with the reason "possible conflict: names yarn where it names npm, pnpm", ranked above shared words; it added four tests (issue pair, longer rule, disjoint scopes, block lesson), updated ACCEPTANCE row 56, the GLOSSARY entry and docstrings, and its own unit-test run passed (750 tests).
- I sent a guard bee (haiku, low) to run the `unit tests` cell guard on C2. It is still running.

## Files changed

- this entry. Uncommitted from C2: `solution/lib/nsit/conflicts.py`, `solution/lib/nsit/instructions.py`, `GLOSSARY.md`, `tests/test_conflicts.py`, `tests/ACCEPTANCE.md`.

## Where it stands

Not finished: waiting for the C2 guard, then the inspector.
