**Their words:**

do it wontfix and bug as you recommened

**What I did:**

- I posted a triage comment on #17, starting with the AI-triage disclaimer. It points to `judge.start()` in `solution/lib/nsit/judge.py` (lines 58–79, from commit dbde543, #5) and to the `NeverWaits` tests in `tests/test_background_judge.py`, which pass.
- I removed `needs-triage`, added `wontfix` and `bug`, and closed #17 as "not planned". I checked afterwards: the issue is closed with only those two labels.
- Nothing was written to `.out-of-scope/`, because the request was already built, not turned down.

**Files changed:** none (only this log entry)

**Where it stands:** Done: #17 is closed as wontfix (already implemented).
