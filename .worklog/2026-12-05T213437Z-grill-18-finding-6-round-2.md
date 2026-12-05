**Their words:**

what you suggested

**What I did:**

- I took that as accepting all five round-1 recommendations for #18 finding 6:
  - make it its own issue
  - share one git snapshot per `ending.check` (the merge log once and only when there is a `branch_merged` lesson, the tips from one `for-each-ref`, HEAD once)
  - limit the merge log with `--since` based on the oldest lesson's `source.time`
  - no time budget
  - four tests
- I found a gap in the 7-day margin. A merge done earlier on another machine and pulled later has an old commit date. It can fall outside the window, and a `base: none` lesson would then never end. I checked that `source.time` is an ISO UTC time written when the lesson is recorded, and that #22's body is a good template for the new issue.
- I asked round 2: widen the margin to 30 days (Q6), and create the issue now (Q7).

**Files changed:** this entry only.

**Where it stands:** waiting for their answers to Q6 and Q7. No issue created yet.
