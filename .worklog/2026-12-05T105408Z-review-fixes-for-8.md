# Review of #8: fixes, and the first live run

## Their words

(no new message from the person since my last entry: this was my own follow-up, after two helper agents reported)

## What I did

- Two helper agents reviewed the commit (one for standards, one against the spec). They reported to me; I did not take their reports as the person's wishes, only as findings to judge.
- I fixed what I agreed with: a secret in a logged command is now redacted before it is cut to length; messages show the cleaned lesson; a rule like "never use floats in src/billing" starts in gate (a path alone is checkable only when the rule is to leave the files alone); "never mind" no longer counts as "never"; freeze and "never" wording is read from the rule and the words Claude passes, not the whole prompt; a target already present in an edit's old text is not a violation; a lesson learned from a failure never counts its own known-good command; a repeated correction counts against the best-matching lesson only. I also removed unused imports, added docstrings and glossary entries (Checkable, Repeated correction), an ADR 0003 note, and merged two near-duplicate helpers in hooks.py.
- I added 6 tests for these; the full suite passes (227 tests).
- I did not do: the bigger restructurings the standards helper listed as smells (moving the similarity code to patterns.py, a named type for the violation result, mode text from cli.py to render.py). I judged them not worth the churn now.
- The first live run (real Claude, 6 headless runs on scratch projects) showed a "never" command lesson starting in block, two repeated corrections counted, and the lesson moving remind -> block. Claude obeyed the lessons on its own in b2 and c4, so no hook refusal was seen; I changed those two prompts to insist on the action and started a second run, not finished yet.
- `./check` fails only on the empty README.md, which is also empty on main (issue #14), not from this work.

## Files changed

In `../nsit-8` (branch feature/8-escalate-and-block): solution/lib/nsit/{enforce,hooks,lesson,store,cli}.py, solution/skills/record-lesson/SKILL.md, GLOSSARY.md, docs/adr/{0003,0007}.md, tests/test_escalate_and_block.py, tests/live/block/{run.sh,summarize.py}.

## Where it stands

Not finished. Committed and green; waiting on the second live run. Then I note its outcome on #8, and merge and close are the last step (not done yet).
