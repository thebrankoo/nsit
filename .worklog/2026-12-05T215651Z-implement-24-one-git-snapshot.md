# Implement #24: one git snapshot per end check

**Their words:**

/mattpocock-skills:implement #24

**What I did:**

- I fetched #24 ("branch_merged end checks run a full git history walk per lesson") and made the branch `feature/24-one-git-snapshot` off `main`.
- I worked test-first. The seams were the ones the issue set: count git calls by wrapping `ending._git` in a driver process, and check what ends through the hooks. I added five tests to `tests/test_end_conditions.py`:
  - three `branch_merged` lessons read the merge log once;
  - with no `branch_merged` lesson, a check runs no git command at all;
  - a merge inside the 30-day window still ends the lesson, and an older merge that names the branch is outside it;
  - a lesson with a missing or with an unreadable `source.time` still ends: the log is then read without `--since`.
- In `ending.py` I added `GitState`, read once per check. Its parts load lazily: the merge log, every branch tip from one `for-each-ref`, the checked-out branch and short HEAD. `merge-base --is-ancestor` still runs per lesson, and now also goes through `_git`. The merge log gets `--since` set to 30 days before the oldest `branch_merged` lesson. On a 200,000-commit history the merge log took 0.47 s for the whole walk and 0.09 s with a window.
- Partway through I found that someone else had switched the main checkout to `feature/25-fix-lesson-variant-violation` and was editing `enforce.py` there. I moved my two files into a new worktree, `../nsit-24`, on the #24 branch. I checked that the moved diff matched byte for byte. Then I restored only those two files in the main checkout. I did not touch the #25 changes.
- Two helper agents reviewed the work. The standards reviewer found no hard violations; it suggested making `met`'s git state required, plus some naming fixes and a stale docstring in `test_lessons_read_once.py`. The spec reviewer said everything the issue asked for is there. It pointed out that `on_add` now uses the window too, so an old merge (more than 30 days before) whose message names the branch no longer refuses a new lesson. I applied the small fixes and wrote that behaviour change into the second commit message. I left two larger suggestions alone: a shared counting-hook helper in the harness, and peeling tag objects in `for-each-ref`.
- The full suite passes, 455 tests. `./check` shows no FAIL, and one WARN about personal paths in two older work-log entries.

**Files changed:**

- solution/lib/nsit/ending.py
- tests/test_end_conditions.py
- tests/test_lessons_read_once.py (docstring only)
- .worklog/2026-12-05T215651Z-implement-24-one-git-snapshot.md

**Where it stands:** Not finished. The work is done and reviewed, with two commits on `feature/24-one-git-snapshot` in the `../nsit-24` worktree. It is waiting for the person: the merge into `main` and closing #24 aren't done yet.
