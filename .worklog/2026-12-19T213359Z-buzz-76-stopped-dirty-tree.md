**Their words:**
/beehive:buzz gh 76 swarm

**What I did:**
I read the arguments as flower `gh:76` (GitHub issue #76, flower ID GH-76) with a swarm of 3. I checked the hive: the rules file is there, flights are gitignored, the hive config is valid, and briefs exist for the inspector and the grader. I fetched the issue title to confirm it exists: "A command running a script that moved is not refused before it runs, though git knows where it went".
I stopped the flight before any bee ran because the working tree is not clean. The `verifier` submodule has an edited `.gitignore` and untracked files, and the earlier entry `.worklog/2026-12-19T213158Z-merge-75-push.md` is uncommitted. I made no branch, wrote no snapshot and changed nothing else.

**Files changed:**
- .worklog/2026-12-19T213359Z-buzz-76-stopped-dirty-tree.md (this entry)

**Where it stands:**
Blocked. The flight needs a clean working tree. Waiting for the person to clean up `verifier` and commit the earlier work-log entry, then fly again.
