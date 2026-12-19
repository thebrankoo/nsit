**Their words:** /mattpocock-skills:diagnosing-bugs take a look at this feedback,analyze it and find bugs [pasted: a judge's feedback report on the plugin (stage table, hidden scenarios, what stood out, what held it back, next steps), about 120 lines]

**What I did:**
- I read the verifier's runs of `replace_conflict` and pulled the c5 session out of the latest run (20261208T230245Z). The c5 failure was never looked into before.
- I built a repro that needs no model: a script in my scratchpad that sets up a temporary project, adds the npm lesson and the money lesson, then adds the yarn lesson. It fails every time and runs in under a second. `nsit add` names only the unrelated money lesson as a possible conflict and never names the npm lesson, so Claude chose `--distinct` and both rules stayed active.
- I narrowed it to two lessons and tested three hypotheses. Root cause: `conflicts.candidates` has no rival-tools signal (npm / pnpm / yarn), though `instructions.py` already has one (`ALTERNATIVES`, `_rivals`). Word overlap alone misses it: "install" and "installing" don't match, and "yarn is our package manager" shares only "package" with the npm rule. Adding -ing stemming fixed one wording but not the other. Adding the rival-tools signal fixed both.
- I checked four other claims in the feedback against the code. Each lesson needs a why (`lesson.py:244`). A refused supersede of a gate or block lesson is not saved anywhere for the session-start message (`cli.py:352`). Stale paths are checked only after a move or at session start, never in the check that runs before a command. Task scopes need a keyword in the person's message. I did not reproduce the hidden scenarios: their scripts aren't available.
- I changed no code. I did not file issues or start a branch.

**Files changed:** this work-log entry only (the repro script is in the session scratchpad, outside the repo).

**Where it stands:** Diagnosis is done, and the fix is waiting for them. The c5 bug is confirmed and its root cause found. The fix needs an issue and a branch under the repo workflow. I offered to file it and fix it test-first.
