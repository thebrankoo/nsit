**Their words:**

> how did you conclude command cant become lession is bug?

(Their answer to my question on whether to fix the plugin bugs before re-recording the demo.)

**What I did:**

- The second real recording finished: two Claude sessions through `try-plugin` in `../nsit-demo-shop`, 16 prompts, about 9 minutes. I read the screen at the end of every step.
- Most moments worked on camera:
  - integer cents recorded always-on, with who, when, why and the person's words;
  - the billing tax rule shown in session 2 when per-line tax was asked for;
  - the key redacted to `[REDACTED:api-key]`;
  - `--no-verify` refused in session 2 from lesson L-0005;
  - the `src/payments` → `src/pay` rename repaired L-0004's scope and fixed the `CLAUDE.md` line;
  - the `CLAUDE.md` "Use npm" line fixed in place when switching to yarn;
  - a subagent run;
  - `nsit list`.
- Some moments did not work:
  - a failure did not become a lesson;
  - "Don't touch src/legacy/ until feature/redesign is merged" was stored as remind;
  - the merge Claude did in a worktree did not end the lesson, so Claude ended it by hand;
  - a "Teach auto mode?" dialog swallowed the pnpm prompt.
- To answer their question, I read `failures.json`, the session transcript, `failures.py` and `lesson.py`. `failures.py:132` cuts the saved command to 400 characters, which dropped the failing `npm test` from a compound heredoc command. `lesson.py:331` then requires `scope.commands` to match that cut-off text, so `nsit add` refused twice and suggested the regex `^totalCents <( |$)`.
- I explained this, said how sure I am of each of the three bugs, and asked again whether to fix first or re-record now.

**Files changed:** none in this repo besides this entry. `../nsit-demo-shop` was changed by the recorded Claude sessions themselves (lessons, commits, the redesign merge, the `src/pay` rename).

**Where it stands:** waiting for them. They need to decide between fixing the plugin bugs and then re-recording, or re-recording now and filing issues. No video yet.
