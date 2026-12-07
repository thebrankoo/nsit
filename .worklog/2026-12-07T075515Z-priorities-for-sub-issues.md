**Their words:**

can you add priorities to these newly created bugs so i can decide whats worth of fixing for deadline

**What I did:**

- I read `docs/challenge-brief.md` to see the six scored jobs and the hand-in date, then ranked #31–#40 by harm to those jobs, how likely a trial run is to hit the problem, and how cheap the fix is.
- I created three GitHub labels (`priority: P1`, `priority: P2`, `priority: P3`) and applied one to each of #31–#40: P1 on #33, #36, #37; P2 on #31, #32, #34, #39; P3 on #35, #38, #40. I checked the result with `gh issue list`.
- I posted a comment on #29 with the same ranking and my reason for each. The effort figures are my own guesses, not measured.
- I changed no code and did not run tests. A session hook added a note about recording lessons; there was nothing in this turn to record, so I recorded none.

**Files changed:** none (besides this entry)

**Where it stands:** done. They decide which of the P1 and P2 issues to fix before the deadline. #36 and #37 still need their decisions first.
