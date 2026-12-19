**Their words:** give me impplementation order of the issues

**What I did:**
- I suggested an order for the sub-issues of #73: #74, #75, #76, #77, #78.
- I based it on how the issues depend on each other and which files they touch:
  - #74 comes first: it is P1, already reproduced and small.
  - #75 follows because once #74 is fixed, its refusals happen more often.
  - #76 is separate, but it shares `hooks.py` with #75.
  - #77 is small and touches different files.
  - #78 comes last because it needs a design choice, probably an ADR.
- I didn't change anything on GitHub or in the code.

**Files changed:** this work-log entry only.

**Where it stands:** Waiting for them to pick the order or start on #74.
