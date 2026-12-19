**Their words:** file all bugs with the same parent which is called feedback bugs

**What I did:**
- I created the parent issue #73 "Feedback bugs" with `gh`. It holds a short summary of the judge's feedback and says why the hidden scenarios are not filed one by one: their scripts aren't available, so I couldn't reproduce them.
- I filed five issues and linked each one to #73 as a GitHub sub-issue, through the sub-issues API because the local `gh` (2.74) has no `--parent`:
  - #74 The conflict check misses a lesson naming a rival tool (yarn vs npm). Labels: bug, P1. It includes the repro and the root cause from my last diagnosis.
  - #75 A refused change to a gate or block lesson is never shown again. Labels: bug, P2. It builds on #69, which is closed.
  - #76 A command running a script that moved is not refused before it runs. Labels: bug, P2.
  - #77 `nsit add` needs a why the person never gave. Labels: enhancement, P3.
  - #78 A task-scoped lesson never comes up on an edit to the files it governs. Labels: enhancement, P3.
- Every issue also has the needs-triage label. I wrote the issue bodies in my scratchpad first.

**Files changed:** this work-log entry only (the issues are on GitHub).

**Where it stands:** Done: the parent and its five sub-issues are filed and linked. No fixes have been started.
