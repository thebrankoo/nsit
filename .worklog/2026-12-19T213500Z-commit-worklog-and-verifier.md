**Their words:**
commit the two work-log entries on main. For verifier, either commit that work inside the submodule

**What I did:**
Before committing, I looked at the pending work in the `verifier` submodule and checked it for real secrets. `scenarios/secrets.py` only plants canary tokens it makes for each trial. I committed all of that work inside the submodule on its `main` branch (8a989da, "Add verifier harness, scenarios, probes and findings"). That commit includes a `.gitignore` edit that stops ignoring `.DS_Store`, which was already in the working tree.
On `main` in this repo, I committed the new submodule pointer, the two earlier work-log entries and this entry in one commit. I pushed nothing.

**Files changed:**
- verifier (submodule pointer; inside it: .gitignore, FINDINGS.md, README.md, nsitv/, probes/prompt-origin/, probes/prompt-origin-sources/, run.py, scenarios/, triage.py)
- .worklog/2026-12-19T213158Z-merge-75-push.md
- .worklog/2026-12-19T213359Z-buzz-76-stopped-dirty-tree.md
- .worklog/2026-12-19T213500Z-commit-worklog-and-verifier.md

**Where it stands:**
Done. The working tree is clean, so the flight on issue #76 can be started again with `/beehive:buzz gh:76 --swarm`.
