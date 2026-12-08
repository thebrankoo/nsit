**Their words:**

/mattpocock-skills:triage 66

**What I did:**

- I read issue #66 (a command-scoped remind lesson shows only after a failed command), its labels (bug, needs-triage, priority: P1) and the triage label map. There is no `.out-of-scope/` folder, so nothing was rejected before.
- I checked the code. `post_tool_use` in `solution/lib/nsit/hooks.py` only counts violations and runs `_bash_worked` for Bash. Only `post_tool_use_failure` shows command-scoped lessons. So the claim holds: `cmd | tail` exits 0 and the lesson stays silent. I did not replay the hook payloads myself; the issue already lists a replay.
- I found that ADR 0006 chose this on purpose ("it comes up next to the error of a failing command it covers"), while README line 53 promises "the first time Claude runs a matching command". The fix means changing that decision.
- I recommended bug + ready-for-agent once the maintainer settles two points: amending ADR 0006, and whether the failure path keeps showing the lesson every time. I posted nothing and changed no labels while I wait for their answer.

**Files changed:** none (only this entry)

**Where it stands:** waiting for them to decide on the design points before I post a brief or change labels.
