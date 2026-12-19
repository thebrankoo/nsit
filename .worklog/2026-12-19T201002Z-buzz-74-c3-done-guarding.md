# Buzz #74: C3 worker done, guard running

## Their words

(no new message from the person since the last entry)

## What I did

- The C3 worker bee (haiku, medium, attempt 1) reported STATUS: DONE. It told me `words()` now strips a trailing `ing` when at least 4 letters remain (installing -> install, linting -> lint; thing, string, bring unchanged), it added `test_a_word_and_its_ing_form_are_shared_words` and listed it in ACCEPTANCE row 56, and its own unit-test run passed (751 tests).
- I sent a guard bee (haiku, low) to run the `unit tests` cell guard on C3. It is still running.

## Files changed

- this entry. Uncommitted from C3: `solution/lib/nsit/conflicts.py`, `tests/test_conflicts.py`, `tests/ACCEPTANCE.md`.

## Where it stands

Not finished: waiting for the C3 guard, then the inspector.
