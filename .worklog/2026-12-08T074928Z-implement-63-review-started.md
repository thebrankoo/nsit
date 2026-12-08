# Implement #63, review started

## Their words

/mattpocock-skills:implement 63

## What I did

I fetched issue #63 ("branch_merged must mean merged into the main line, not the checked-out branch") and branched `feature/63-branch-merged-main-line` off `main`.
I wrote tests first (new class `MergedIntoTheMainLine` in `tests/test_end_conditions.py`: worktree merge, checkout-main-and-back, fast-forward of main, merge into another feature branch only, master-only, origin/HEAD-only, detached HEAD, no main line), saw them fail, then changed `solution/lib/nsit/ending.py`: the merge log reads `HEAD` and the main line in one `git log`, and the fast-forward check looks at both. I updated the record-lesson skill line about `branch_merged`.
I ran the full suite (724 tests, OK) and `./check` (no FAIL, 2 WARN about the worklog, which were already there). I committed as 87e45cf.
I started the two-axis code review: two helper agents (Standards and Spec) are running in the background; I don't know their results yet.

## Files changed

solution/lib/nsit/ending.py, solution/skills/record-lesson/SKILL.md, tests/test_end_conditions.py

## Where it stands

Not finished: waiting for the two review agents. Not merged into `main` and issue #63 not closed yet; that happens after review findings are handled.
