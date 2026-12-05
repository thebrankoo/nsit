# Grill #18 finding 5, round 2

**Their words:**

a

**What I did:**

- They chose (a): finding 5 becomes its own small `ready-for-agent` issue.
- I looked at how `tests/test_failures.py` drives the hooks and which code calls `fixed_by`, `mark_lesson` and `_mutate`.
- I asked round 2:
  - the fix: return early without the lock, and have `_mutate` skip the save when nothing changed
  - the two new tests
  - no cleanup of files that already exist
  - how to file the issue and the correction comment on #18

**Files changed:** none

**Where it stands:** waiting for them to answer round 2. No issue has been filed yet.
