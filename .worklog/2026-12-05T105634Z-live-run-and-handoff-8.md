# Live run for #8, noted on the issue

## Their words

(no new message from the person since my last entry: the second live run finished, which I had started)

## What I did

- I read the second live run (real Claude, headless, six runs). It showed the plugin refusing `npm install left-pad` (b2) and the pricing edit (c4), Claude quoting the refusal and not working around it, and two repeated corrections escalating a remind lesson to block.
- The refusal text said "a lesson that was broken before", which is wrong for a "never" lesson that starts in block, so I reworded it and reran the tests (227 pass).
- I posted the live outcome as a comment on issue #8, as its last acceptance criterion asks. It says plainly that a violation counted from a real Edit/Bash call by Claude was only covered by the simulated tests.
- I did not merge into `main` and did not close #8: `./check` still fails on the empty README.md (also empty on main, issue #14), and the main folder has uncommitted work from the parallel sessions that a merge there could disturb. I left that decision to the person.

## Files changed

In `../nsit-8` (branch feature/8-escalate-and-block): solution/lib/nsit/render.py; this log entry. On GitHub: one comment on issue #8.

## Where it stands

Done on the branch, waiting for them: merge `feature/8-escalate-and-block` into `main` with `--no-ff` and close #8.
