# Implement #23: read the lesson files once per hook

## Their words

yes all

## What I did

I took "yes all" as yes to all four questions. I opened #23 (finding 7 of #18, label `ready-for-agent`) and commented on #18. I cut `feature/23-load-lessons-once` from `main` (my first checkout of `main` failed because `main` is checked out in the `nsit-19` worktree, so I reset the new branch onto `main` with `git reset --keep`).
In `solution/lib/nsit/hooks.py`, `_ranked`, `_covering`, `_in_block`, `_block`, `_block_command`, `_gate`, `_gate_command`, `_inject` and `_repeated_corrections` take an optional preloaded list. `pre_tool_use` and `user_prompt_submit` now call `store.lessons()` once and pass it on. `post_tool_use` and `Store` are unchanged.
I added `tests/test_lessons_read_once.py`, which counts how often a lesson file is parsed per hook call. On the old code 7 of its 8 tests fail with 10 parses instead of 5; the 8th (a block-mode Bash refusal) already read once and stays as a guard. With the change all 8 pass. The full suite (450 tests) passes and `./check` has no FAIL (2 WARN that were there before: uncommitted work-log entries and personal paths in 3 old entries). I committed the code and the test on the branch. I did not commit your `CLAUDE.md` change or `verifier/`.
I have not reviewed it with a second pair of eyes and have not merged.

## Files changed

solution/lib/nsit/hooks.py, tests/test_lessons_read_once.py

## Where it stands

Implemented and committed on `feature/23-load-lessons-once`, tests and `./check` green. Not reviewed, not merged, issue #23 still open: waiting for them to say whether to review and merge.
