**Their words:**

(No new message from the person since my last entry. Only automatic background notices arrived.)

**What I did:**

- The third real recording (run3, about 7.5 minutes) finished. I rebuilt the screen after every step and read them.
- It worked on camera:
  - with the #61 fix, the failed `npm test` became lesson L-0002 ("run `npm run test:unit`");
  - the staging key was stored as `[REDACTED:api-key]`;
  - Claude refused `--no-verify` citing L-0007;
  - L-0005 (`src/legacy`) ended by itself at the merge;
  - the `src/payments` → `src/pay` rename repaired L-0006's scope;
  - a subagent ran;
  - the overview of what nsit keeps.
- It did not work:
  - a Claude question dialog swallowed the "edit src/legacy" prompt, so the blocked edit was never shown;
  - switching to yarn needed the person to run `nsit end L-0003`, so Claude left a draft.
- I reset `../nsit-demo-shop` and started run4. It tells Claude not to ask questions on the per-line tax prompt, and the driver presses Esc on a question dialog.

**Files changed:** none in this repo besides this entry. `../nsit-demo-shop` is changed by the recorded session.

**Where it stands:** not finished. Run4 is recording; the cut and the video come next.
