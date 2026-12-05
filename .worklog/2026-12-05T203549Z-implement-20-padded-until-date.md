# Implement #20: pad and compare until.date as a date

## Their words

- `/context` (local command; it showed context usage, nothing for me to do)
- `/mattpocock-skills:implement 20`

## What I did

- I fetched #20 ("until.date accepts a day without zero padding, then compares it as text") and made `feature/20-padded-until-date` off `main`.
- Switching branches carried the uncommitted work of #19 (scope.py, stale.py, conflicts.py, SKILL.md and four test files) onto the new branch. I moved only those files into a named git stash, "wip #19 bare-name-any-folder (moved off feature/20)", so #20 stays clean. Nothing was lost: on `feature/19-bare-name-any-folder` it comes back with `git stash pop`. `CLAUDE.md` (their edit) and `verifier/` I left where they were.
- I worked test-first at the seams agreed in the grilling (`nsit add` and session start), one slice at a time, each seen failing first:
  1. an unpadded day is stored zero-padded;
  2. a lesson already on disk with `2026-12-5` ends on 5 December;
  3. `2026-2-1` is refused as already past, and `2026-13-01` and `2026-12-32` are still rejected.
- The fix is one helper, `normal_date`, in `lesson.py`, used by `_until` and by `ending.met`.
- I checked that the three new tests fail without the fix and pass with it.
- I ran the whole suite (433 tests, all OK) and `./check` (no FAIL; the 2 WARNs were there before: uncommitted work-log entries and a personal path in an old entry).
- I did the code review myself, in one pass for both axes (standards and spec), without helper agents; the diff is small. It found nothing against the spec. It found one portability point, which I fixed: `strftime("%Y")` does not pad years below 1000 on Linux, so the helper now uses `isoformat()`. I re-ran the affected test files after that.
- I committed #20's code, tests and this entry (and the earlier #20 entry) on the branch. I did not merge it into `main` or close #20: the merge is for you to say.

## Files changed

solution/lib/nsit/lesson.py, solution/lib/nsit/ending.py, tests/test_end_conditions.py, .worklog/ (this entry)

## Where it stands

Done on `feature/20-padded-until-date`, waiting for them: merge into `main` with `git merge --no-ff` and close #20 when they say. #19's work is in the stash, not committed anywhere.
