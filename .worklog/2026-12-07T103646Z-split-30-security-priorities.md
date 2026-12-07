**Their words:**

/mattpocock-skills:triage security issues and assign priorities

(answer to my question on how to record them) Split all 11 into issues

**What I did:**

- I read #30, its 11 security items S1–S11, the six scored jobs in `docs/challenge-brief.md`, and checked that the S2 quote-stripping code is still in `solution/lib/nsit/approve.py`.
- I ranked the items by harm to a scored job or to the person, how likely a trial run is to hit it, and how much the fix costs: P1 for S1, S3 and S2; P2 for S7, S5 and S4; P3 for S8, S6, S10, S9 and S11. The fix costs are my own estimates, not measured.
- I asked how to record the priorities. They chose one issue per item.
- I opened #42–#52, one per item. Each one quotes its section of #30, with no exploit strings, and gives the priority and the reason for it. Each has `bug` (`enhancement` for S11), `needs-triage` and a `priority:` label. I checked the labels with `gh issue list`.
- I posted a comment on #30 that maps each item to its issue, grouped by priority.
- I changed no code. A session hook asked me to record lessons. Nothing in this turn was a lesson, so I recorded none.

**Files changed:** none (besides this entry)

**Where it stands:** done. #42–#52 wait for grilling. Round 1 of the S1 grilling (#42) is still waiting for their answers.
