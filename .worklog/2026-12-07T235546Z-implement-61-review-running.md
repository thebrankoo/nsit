# Implement #61: keep the main part of a failed command

## Their words

/mattpocock-skills:implement 61

## What I did

- I fetched issue #61 and its triage brief, then branched `feature/61-keep-main-part` off `main`.
- I wrote `tests/test_compound_failures.py` first (12 tests, hook + CLI through `tests/harness.py`, the seam the brief's acceptance criteria already name) and watched 4 of them fail.
- `scope.command_parts` now skips heredoc bodies and their closing line (`<<WORD`, `<<'WORD'`, `<<"WORD"`, `<<-WORD`); the line that opens the heredoc is still a part.
- `failures.record` and `failures.fixed_by` now keep the main part of the command, worked out from the raw command before whitespace is collapsed. The whole squashed command is still passed through redaction (as a field that is never kept), so a secret anywhere is still caught. `failures.similar` compares main parts.
- I updated ADR 0006 (it said a failure keeps "the command"; it now says the main part, and why).
- The 12 new tests pass. The full suite (694 tests) passes and `./check` has no FAIL (2 WARNs, both about older work-log entries).
- I started the `code-review` skill. Two helper agents (one for standards, one for the spec) are running; I don't know their findings yet.
- I have not committed or merged anything.

## Files changed

- solution/lib/nsit/scope.py
- solution/lib/nsit/failures.py
- tests/test_compound_failures.py (new)
- docs/adr/0006-learn-from-failures-with-evidence.md
- .worklog/2026-12-07T235546Z-implement-61-review-running.md

## Where it stands

Not finished. Code and tests are done and green; waiting on the two review agents, then I fix what they find, commit to `feature/61-keep-main-part`, and leave the merge into `main` and closing #61 for the next step.
