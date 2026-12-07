**Their words:**

> Figure out why test is failing

**What I did:**

- I read `test_the_judge_is_never_started_for_it`, the `Typed` setup with its fake judge, `harness.wait_for_verdict` and `solution/lib/nsit/judge.py`.
- Hypothesis: the judge started for `fresh()`'s "work on the project" turn is detached. It answers NONE and sometimes writes its verdict after the next message has cleared the older ones. `wait_for_verdict()` returns any verdict file, so it picks that one up before the pnpm judge has run.
- To check it, I made the test print the verdict file it got, ran it 6 times, then restored the file with `git checkout`. All 6 runs failed, and each time the verdict was `NONE` for a different `prompt_id` than the current turn's. That confirms the hypothesis.
- The plugin itself is not affected: Stop reads only the verdict whose `prompt_id` matches the turn.
- I fixed nothing.

**Files changed:** none (only this log entry; the test was edited temporarily and restored)

**Where it stands:** Diagnosed and not fixed. Waiting for them to choose: a test-harness fix in its own issue and branch, or folding it into the #43 branch.
