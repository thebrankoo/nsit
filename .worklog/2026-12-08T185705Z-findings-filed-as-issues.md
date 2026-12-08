**Their words:**

file the findings as issues with priorities

**What I did:**

- I read `docs/agents/issue-tracker.md` and `triage-labels.md`, listed the existing issues, and read #61, #62 and #64 because they overlap with my findings (the author already knew about the `| tail` habit, and #64 narrowed the "offer a fix" rule on purpose). I linked them in the new issues and did not call anything a regression.
- I filed seven issues on thebrankoo/nsit, each with `needs-triage` and a priority label (the repo's `priority: P1/P2/P3`): #66 (P1) command lessons shown only after a failure; #67 (P2) failure lesson dead end; #68 (P3) retraction read as a repeat; #69 (P2) a change of mind cannot replace gate or block, and the refusal can be swallowed by a short-reply request; #70 (P3) text end condition on a block lesson; #71 (P2, documentation) the first Write of a new file is refused for a remind lesson; #72 (P3) three polish items.
- My first create calls left literal backslashes before backticks in the bodies. I noticed, edited all seven bodies and titles, and checked none are left.
- The priorities are my judgement. P1 means "fix before the deadline" in this repo's own labels; I gave it only to #66 because it breaks the headline "learn from what went wrong" job in the common case and the fix is small. The repo is public, so I left out the fake keys and any personal paths. I did not start any fix, branch or merge.

**Files changed:** none in the repo besides this entry. Seven GitHub issues created: #66 to #72.

**Where it stands:** done. Waiting for them to confirm or change the priorities and say which to fix first.
