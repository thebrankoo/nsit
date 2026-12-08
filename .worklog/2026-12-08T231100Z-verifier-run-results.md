# Verifier run results

**Their words:** (no new message; a background-task notification said the run finished)

**What I did:** I read the pass/fail lines from the log of `./run.py all`. All 12 scenarios ran, and `exploratory_day` did not crash this time ($1.32). I did not open the evidence behind any failure, and I did not run the bug-report writer (`triage.py`).
Failures: `replace_conflict` c5 (a yarn change of mind left the npm block lesson active; I think this is the #69 rule that only the person lifts a block, but I did not check). `hooks_contract` 2 FAILs: a command-scoped remind lesson is not shown after a command that exits 0, and a retraction ("scratch that") is treated as the rule said again. Both also failed last run.
Gaps: `ends_when` e2/e3 and `gate_block` d3 had `nsit list` permission-denied (it was piped into `head`); `hooks_contract` has a GAP for a failed `npm test` followed by `node --test` (no failure offer).

**Files changed:** none (new folders under `verifier/runs/`).

**Where it stands:** done as a run; the failures are not investigated or filed.
