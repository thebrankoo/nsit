# Implement #8 on its own worktree

## Their words

/mattpocock-skills:implement #8 on separate worktree and branch since other work will be done in this repo in parallel

## What I did

- I fetched issue #8 ("Count violations, escalate, and block a rule that keeps getting broken") and made a separate worktree `../nsit-8` on a new branch `feature/8-escalate-and-block` off `main`, so the parallel work in the main folder is untouched.
- I wrote the tests first at the two entry points the suite already uses (hook dispatcher, `nsit` CLI): `tests/test_escalate_and_block.py` (30 tests) and two helpers in `tests/harness.py`; they failed, then I implemented until they passed.
- I added violation counting after Edit/Write/MultiEdit/NotebookEdit/Bash, escalation at 2 (block, or gate when not checkable), counting repeated corrections at prompt time, refusal every time of block lessons in PreToolUse, "never"/"must not" starting modes, and `target`/`polarity` validation. I also updated the CLI text, the record-lesson skill, the glossary and added ADR 0007.
- I updated one existing test that pinned the old PostToolUse matcher. The full suite passed (221 tests) and I committed on the branch.
- I started the review: two helper agents (standards, spec) are running and have not reported yet. I also wrote the live scenario `tests/live/block/` and started it in the background with real Claude; no result yet.

## Files changed

In `../nsit-8` (branch feature/8-escalate-and-block): solution/lib/nsit/{enforce,hooks,lesson,render,scope,store,cli}.py, solution/hooks/hooks.json, solution/skills/record-lesson/SKILL.md, GLOSSARY.md, docs/adr/0007-block-only-what-can-be-checked.md, tests/{harness,test_hooks,test_escalate_and_block}.py, tests/live/block/{run.sh,summarize.py} (live files not yet committed).

## Where it stands

Not finished. Implementation committed and green; waiting on the two review agents and the live run. Not merged, issue #8 still open.
