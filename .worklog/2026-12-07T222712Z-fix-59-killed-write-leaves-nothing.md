# Fix #59: a killed write leaves nothing behind in the committed folder

## Their words

/implement fix issue #59 (the skill text said: "Read CLAUDE.md, then implement the plan from your last response." There was no earlier plan in this chat, so I worked from the issue itself.)

## What I did

I read issue #59 and `docs/research/race-condition-tests.md` (R6), then branched `feature/59-killed-write-leaves-nothing` off `main`.
I changed `_write_atomic` in `store.py` so every write uses a temporary name of its own (pid plus random token), and lesson writes put that temporary file in the gitignored `.state/` instead of next to the lesson. I also moved the drafts write and the reported-findings write onto the same helper, so none of them share a fixed `.tmp` name any more.
In `tests/test_sessions_race.py` I removed the `expectedFailure` marker from the kill-before-replace test and added a test where two threads write the same file at once and must use different temporary files.
I ran the whole suite (673 tests, OK, 4 expected failures that belong to other issues) and `./check` (no FAIL; 2 WARNs about the work log that were already there). I reviewed the diff myself; no helper agent was used.
Then I committed, merged into `main` with `--no-ff`, pushed and closed #59, as lesson L-0002 allows.

## Files changed

- solution/lib/nsit/store.py
- solution/lib/nsit/drafts.py
- solution/lib/nsit/stale.py
- tests/test_sessions_race.py
- .worklog/2026-12-07T222712Z-fix-59-killed-write-leaves-nothing.md

## Where it stands

Done. A temporary file left by a killed write now stays in `.state/` (gitignored) and is not swept; it is harmless but not cleaned up.
