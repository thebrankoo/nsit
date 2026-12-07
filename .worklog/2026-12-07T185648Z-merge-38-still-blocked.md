**Their words:**

I ended L-0001, go ahead and merge also after merge worklog and security test md

**What I did:**

- Before merging, I checked the lesson. `.claude/nsit/lessons/L-0001-after-an-issue-branch-is-merged.md` still says `status: "active"`, `mode: "block"`. There is no archive folder, and `nsit list` lists L-0001 as active block. A `git merge --no-ff` would be refused again, so I did not run it.
- My guess: they ran `nsit end` with the `!` prefix inside this session. That shell has `CLAUDECODE=1`, so `nsit end` takes the call as Claude's and refuses to end a block lesson (ADR 0012). I have not confirmed this.
- I did not end or edit the lesson myself, and I did not merge, push, close #38, or commit the other work-log entries or `docs/research/security-tests.md`.

**Files changed:**

- none (this entry only)

**Where it stands:**

Blocked on them. L-0001 is still active in block mode. Once they end it from a terminal outside Claude Code, or edit or delete the file, I will merge #38 into `main` and push. Then I will close #38 and commit the remaining work-log entries and `docs/research/security-tests.md`.
