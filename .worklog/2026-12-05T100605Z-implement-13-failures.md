# Implement #13: learn from failed commands

## Their words

/mattpocock-skills:implement #13

## What I did

- I fetched issue #13 ("Learn from failed commands") and branched `feature/13-learn-from-failed-commands` off `main`.
- I wrote the tests first (`tests/test_failures.py`, 31 tests, red), then the code: a new `failures.py` that keeps failed Bash commands in a gitignored `failures.json`; handlers for PostToolUseFailure and for Bash results in PostToolUse; command-scope matching; a gate on the first Bash command for gate-mode lessons; `from_failure` on `nsit add` that fills the lesson's `evidence`; skill text, glossary and ADR 0006.
- The full suite passes (182 tests). `./check` has one FAIL, `README.md` is empty, which this issue doesn't touch.
- I committed the work on the branch (407a547).
- I started two review sub-agents (standards, spec) in the background; their results had not arrived when I wrote this. I also wrote the live scenario script `tests/live/failures/run.sh`; I have not run it yet.

## Files changed

GLOSSARY.md, docs/adr/0006-learn-from-failures-with-evidence.md, solution/hooks/hooks.json, solution/lib/nsit/{cli,failures,hooks,lesson,render,scope,store}.py, solution/skills/record-lesson/SKILL.md, tests/harness.py, tests/test_failures.py, tests/test_hooks.py, tests/live/failures/{run.sh,summarize.py}

## Where it stands

Not finished: review findings to apply, live scenario to run and note on the issue, then merge and close once `./check` allows.
