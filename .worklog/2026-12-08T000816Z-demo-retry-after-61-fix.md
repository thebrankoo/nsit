**Their words:**

> I implemented fix for 61 so retry demo

**What I did:**

- I reset `../nsit-demo-shop` to its starting state: `main` back to the commit that names `src/payments/` in `CLAUDE.md`, the run-2 branch deleted, `.claude/` and `src/pay` removed. `feature/redesign` is unmerged again.
- I changed my recording driver to dismiss Claude Code's "Teach auto mode?" dialog, which swallowed a prompt last time.
- I made two small prompt changes in the scenario so it avoids #62 and #63, which are not fixed: "Never touch src/legacy/ …" and "Check out main and merge feature/redesign into it."
- I started a third real recording (two Claude sessions, 16 prompts, about 9 minutes) with the #61 fix in place. It is running.

**Files changed:** none in this repo besides this entry. `../nsit-demo-shop` is being changed by the recorded session.

**Where it stands:** not finished. The recording is running; the cut and the video come next.
