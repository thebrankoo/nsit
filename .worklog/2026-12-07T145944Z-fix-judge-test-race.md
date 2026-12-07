**Their words:**

> Fix it here as part of 43

**What I did:**

- I fixed the race in the test harness on the #43 branch, as they asked.
  - `Project` now remembers the `prompt_id` of the last message any session said (`Session.say` sets it).
  - `wait_for_verdict()` waits only for that message's `judge-<prompt_id>.json`, not for any verdict file.
  - None of the 15 callers needed a change.
- `test_the_judge_is_never_started_for_it` passed 6 runs out of 6. Before, it failed in most runs.
- `test_background_judge`, `test_returning_remarks` and `test_typed_messages` all pass (76 tests).
- The full suite passes: OK, with the 7 expected failures.
- I committed the fix and this entry together with the two entries before it.

**Files changed:** tests/harness.py

**Where it stands:** Done on `feature/43-strict-nsit-approval`. #43 is ready to merge into main and close, waiting for their go-ahead.
