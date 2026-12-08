# Implement #61: spec review fixes, committed

## Their words

No new message from the person since my last entry. (The spec reviewer's report arrived as a subagent hand-back, not from the person.)

## What I did

- The spec reviewer (a helper agent I started) said every acceptance criterion has a test, and listed heredoc edge cases that went wrong. It told me it did not run the full suite or `./check`. I re-ran each case myself before fixing.
- I fixed in `scope.command_parts`: `$((x<<EOF))` (arithmetic is skipped), `<<END-X` (words may contain `-` and `.`), `<<\EOF`, and `# cat <<EOF` (a comment runs to the end of the line, so it no longer opens a heredoc). The `<<<word` bug was already fixed in the previous step.
- Not changed: an unclosed heredoc still runs to the end of the command, as bash does. The reviewer's point that `record` now refuses the whole failure when a secret is anywhere in the command is kept on purpose (ADR 0005); I will say so in the hand-over.
- I added tests for these forms. Full suite: 695 tests pass. `./check`: no FAIL, 2 WARNs about older work-log entries.
- I committed to `feature/61-keep-main-part`. I did not merge into `main` or close #61.

## Files changed

- solution/lib/nsit/scope.py
- solution/lib/nsit/failures.py
- tests/test_compound_failures.py
- docs/adr/0006-learn-from-failures-with-evidence.md
- .worklog/ (this entry and the two earlier #61 implement entries)

## Where it stands

Done on the branch, waiting for the person to say to merge into `main` and close #61.
