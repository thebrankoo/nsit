# 67 implemented, review running

## Their words
/mattpocock-skills:implement 67

## What I did
I fetched issue #67 and branched `feature/67-failure-id-dead-end` off main. I changed `nsit add` so a failure lesson without `from_failure` takes the session's one pending failure matching `scope.commands`. With several matches it lists them, and with none it refuses with a plain message. I added `failures.pending`, tests, an ADR 0006 sentence, and a line in the usage text and in the record-lesson skill. I compared sessions by folder name instead of adding a raw session id to `Store`. The full suite passed on a later run (746 tests, OK) after one earlier run with 8 failures that I did not diagnose, and `./check` has 0 FAIL and 2 WARN. I committed as 897ce6d. I started two review sub-agents (standards, spec); their results had not arrived when I wrote this.

## Files changed
solution/lib/nsit/cli.py, solution/lib/nsit/failures.py, solution/skills/record-lesson/SKILL.md, docs/adr/0006-learn-from-failures-with-evidence.md, tests/test_failures.py

## Where it stands
Not finished: waiting for the two reviews. Not merged into main and issue #67 not closed.
