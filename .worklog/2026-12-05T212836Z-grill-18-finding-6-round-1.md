**Their words:**

/mattpocock-skills:grill-me explain and grill if needed for bug in issue 19 . the bug is under number 6

**What I did:**

- I read #19 and #18. #19 is closed, and its point 6 ("No migration") is a decision, not a bug. I took the request to mean #18 finding 6, the issue #19 came from: `branch_merged` makes several git calls per lesson (`solution/lib/nsit/ending.py:114`). I told them about this reading.
- I checked the code. `check` calls `_branch_merged` for each active lesson. Each call runs `rev-parse` on the tip, `git log --merges -n 2000`, and on the fast-forward path also `symbolic-ref`, `merge-base --is-ancestor` and `rev-parse --short HEAD`. Nothing is shared between lessons. It runs at session start and after `git merge|pull|checkout|switch`, under the 10 s hook timeout.
- I built a synthetic repo with 200,000 linear commits in the scratchpad and timed it. `git log --merges -n 2000` takes about 0.44 s there, with or without a commit-graph, because it walks the whole history when there are few merges. `_branch_merged` takes about 0.45 s per lesson. `is-ancestor` and `rev-parse` take almost no time.
- The finding's "half-applied end" claim is weak. Being killed between lessons only leaves the rest for the next check. The non-atomic gap in `end_lesson` (archive write, then unlink) is tiny and does not depend on git.
- I asked round 1 of the grilling questions.

**Files changed:** this entry only. The test repo is in the scratchpad.

**Where it stands:** waiting for their answers to round 1.
