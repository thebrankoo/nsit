# Review of #65: fixes made, merge held

## Their words

none (no new message from the person since my last entry; the text that arrived was the spec review agent's report)

## What I did

The spec review agent said that a failing real command could be dropped when a look-only program ends it: `npm test | tail -20`, `npm test; echo done`, `git push || echo failed`. I ran `scope.main_part` on those commands myself and it confirmed the claim. I changed the keep rule in `solution/lib/nsit/failures.py`: a failure is dropped only when every part of the command, not counting `cd`, is look-only. `similar` still looks at the main part, as before, because that is #64. I added a test for the piped and chained cases. I also fixed the docs points from the standards agent: the failures module docstring, ADR 0006, the GLOSSARY "Failure" entry and the `tests/harness.py` list of tests that import internals. I renamed `_lines` to `_error_lines` and made the look-only helpers private. The full suite (703 tests) passes and `./check` has no FAIL (the same 2 WARN as before). I committed this on the feature branch. I did not merge, because the review did not pass as it first stood, and my fix departs from the brief's wording ("main part means the last non-`cd` part").

## Files changed

solution/lib/nsit/failures.py, tests/test_lookonly_failures.py, tests/harness.py, GLOSSARY.md, docs/adr/0006-learn-from-failures-with-evidence.md, this entry

## Where it stands

Fixed and committed on `feature/65-lookonly-failures-not-kept`, not merged, #65 still open. Waiting for the person to confirm the changed keep rule before I merge.
