# Implement #4: catch decisions and corrections

## Their words

/mattpocock-skills:implement #4

## What I did

- I fetched issue #4, branched `feature/4-catch-decisions-and-corrections` off `main`, and read the spec #1, the prototype findings and the existing hook, CLI and test code.
- I wrote the tests first (hook and CLI seams only, as in the existing harness), saw them fail, then built: the prototype's phrase patterns with a high-precision subset (`patterns.py`), the nudge, the Stop send-back once per turn, `nsit skip`, drafts (`drafts.py`, with `nsit discard` and `from_draft`), drafts at session start, PreCompact saving a draft and printing summary instructions, and the three wording corpora as a regression test with floors.
- I ran the full suite and `./check`. The suite passes (121 tests). `./check` fails only on the missing README, which is issue #14.
- I hand-ran the live scenario with headless `claude -p` four times (about $0.17 in each full run, run twice before the review and once after) and noted its outcome on issue #4.
- I committed, then ran the code review: I started two review helper agents (standards and spec) and read their reports. They reported two real problems: a draft left behind when PreCompact fell in the middle of a turn, and a second send-back after it. I fixed those and some smaller points, and added tests. I judged one claim wrong (a secret in `--reason` is redacted, not refused) and added a test for it.
- I left alone, on purpose: the untyped turn dict, the duplicated id and write code in `drafts.py`, and the small race on `turn.json`. Stop sends Claude back on any flag, as the issue says. #5 narrows that to confirmed flags.
- I did not merge into `main` or close the issue.

## Files changed

solution/hooks/hooks.json, solution/lib/nsit/{patterns,drafts,hooks,cli,render,store,lesson,approve}.py, solution/skills/record-lesson/SKILL.md, tests/{harness,test_hooks,test_catch_remarks}.py, tests/corpora/*, tests/live/catch-remarks/*, GLOSSARY.md, .gitignore. Two tracked `.pyc` files were deleted.

## Where it stands

Done and committed on the feature branch, reviewed, live outcome noted on #4. Waiting for the person to say to merge into `main` and close #4. PreCompact was only simulated, not tried against a real compaction.
