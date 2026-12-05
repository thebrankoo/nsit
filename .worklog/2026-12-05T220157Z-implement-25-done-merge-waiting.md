# Implement #25: a variant of a failure lesson's working command no longer counts

## Their words

- `/mattpocock-skills:implement 25`

## What I did

- Fetched issue #25 ("A variant of a failure lesson's working command counts as a violation, and ends up refused") and created `feature/25-fix-lesson-variant-violation` off `main`.
- Wrote the new tests first (class `FailureLessonCommands` in `tests/test_escalate_and_block.py`) and watched them fail. Then changed `command_violates` in `solution/lib/nsit/enforce.py`. A lesson with `evidence.command` is now broken only when one part of the command equals the failed command (prefix removed, `cd` parts skipped, spaces squashed). `evidence.worked` is no longer read there. A lesson with no failure behind it still counts every match.
- Two of my first tests were wrong, not the code: a block-mode lesson still gets the one-time gate on its first matching command, and the scope regex never matched extra spaces. I fixed the tests.
- Ran the full suite (457 tests, all pass) and `./check` (no FAIL, 2 existing WARNs about the work log). The first full run had 2 failures in a git-call-counting test I did not touch. They did not come back on three later runs and I did not find the cause.
- Ran the code-review skill with two helper agents (standards and spec). I only know what their reports said. The standards agent found ADR 0007 now wrong; I reworded it. It also found a duplicated `cd` filter and a `_squash` copy, which I left. The spec agent found nothing wrong and suggested a prefix test, which I added. I also made the failed-command check ignore a non-text value.
- Committed twice on the branch (877fb84, 3252806). I did not merge into `main` or close the issue.

## Files changed

- `solution/lib/nsit/enforce.py`
- `tests/test_escalate_and_block.py`
- `docs/adr/0007-block-only-what-can-be-checked.md`
- `.worklog/2026-12-05T220157Z-implement-25-done-merge-waiting.md`

## Where it stands

Done on the branch, `./check` green. Waiting for them: merging into `main` with `--no-ff` and closing #25.
