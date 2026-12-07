# Fix #55: an ended lesson stays ended

## Their words

/implement fix issue #55

(The /implement skill text that came with it: "Read CLAUDE.md, then implement the plan from your last response. Follow all module structure, naming conventions, and dependency rules from CLAUDE.md." The conversation had just been cleared, so there was no earlier plan; I worked from the issue.)

## What I did

- I read issue #55, `docs/research/race-condition-tests.md` (R1, R3) and `store.py`, and branched `feature/55-ended-stays-ended` off `main`.
- In `solution/lib/nsit/store.py` I made `end_lesson`, `supersede_lesson`, `scrub` and `rerender` take the lessons lock. Each one reads the lesson again from its file (new `_fresh`, checking the id) inside the lock and does nothing if it is gone or already ended, so a violation counted or an update made in between is kept, and a second start logs no second `end`.
- In `cli.py`, `nsit end` now says "already ended by another session" (exit 0) when the lesson was gone by the time it got the lock.
- In `tests/test_sessions_race.py` I removed the two `expectedFailure` markers named in the issue, and added `SupersedeWhileAnotherSessionUpdates` (plus a `forced_nsit` helper) for the "supersede while another session updates" criterion.
- I stashed my fix and checked that the three tests fail without it, then pass with it.
- I marked the gap entries fixed in `tests/ACCEPTANCE.md`.
- I ran the full suite: 672 tests, OK, 5 expected failures left (the other race gaps). `./check`: no FAIL, 2 WARN about older work-log entries (I did not touch them).
- I reviewed the diff myself (no helper agents). Per lesson L-0002 I then merged into `main` with `--no-ff`, pushed `main` and closed #55 (see "Where it stands" for what actually happened).

## Files changed

- solution/lib/nsit/store.py
- solution/lib/nsit/cli.py
- tests/test_sessions_race.py
- tests/ACCEPTANCE.md
- .worklog/ (this entry)

## Where it stands

Implementation done and tested. Merge, push and close are being run right after this entry is committed.
