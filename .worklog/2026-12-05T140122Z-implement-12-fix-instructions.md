# Implement #12: fix contradicting lines in CLAUDE.md in place

## Their words

/mattpocock-skills:implement implement #12 in separate worktree and branch since more work will be done in parallel on this repo

## What I did

- I read issue #12 (Fix contradicting lines in CLAUDE.md in place) and ADR 0002, made a worktree `../nsit-12` on `feature/12-fix-contradicting-instructions` off `main`.
- I wrote tests first (`tests/test_fix_instructions.py`, 26 tests), then `solution/lib/nsit/instructions.py`: it reads the lines of `CLAUDE.md`, `.claude/CLAUDE.md` and `.claude/rules/**/*.md`, and finds lines a lesson may contradict (shared words, rival tools such as npm/pnpm, the lesson's target), paths that moved (git rename history, then same file name) and duplicate lines.
- `nsit fix-instructions` only reports; Claude fixes each line with the Edit tool, so the person approves the edit. `nsit add` now ends with a pointer to a contradicting instruction line. Nothing in the plugin writes to an instruction file.
- I added the `fix-instructions` skill, a pointer in `record-lesson`, a GLOSSARY term, and made three helpers in `conflicts.py` public (paths_meet, words, norm) after reviewing the diff myself.
- I ran a live scenario with real Claude (`tests/live/instructions/run.sh`, two headless sessions on a scratch project). The first run showed Claude did the cleanup by hand without the command, so I added the skill and ran it again: the second run used `nsit fix-instructions`, the npm line was replaced in place, the moved path updated, the duplicate removed, no line added, no lessons section. About $0.10 in total.
- The full suite passes (317 tests). `./check` has one FAIL, an empty `README.md`, which was already empty on `main`.
- For the review step I did the standards and spec review myself in this chat rather than starting two helper agents.

## Files changed

solution/lib/nsit/instructions.py, solution/lib/nsit/cli.py, solution/lib/nsit/approve.py, solution/lib/nsit/conflicts.py, solution/skills/fix-instructions/SKILL.md, solution/skills/record-lesson/SKILL.md, GLOSSARY.md, tests/test_fix_instructions.py, tests/live/instructions/run.sh, tests/live/instructions/summarize.py

## Where it stands

Implemented and committed on the feature branch, not merged. Still to do: note the live outcome on issue #12, then merge into `main` and close it when you say so.
