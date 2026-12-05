# Implement #21 (U+2028 in a lesson): code written, review running

## Their words

/mattpocock-skills:implement 21

## What I did

- I fetched #21 ("A line-separator character (U+2028) in a lesson loses the whole rule") and created the branch `feature/21-u2028-in-lesson` off `main`.
- I followed the tdd skill with the seams agreed in the grilling (the `nsit add` / `nsit list` / session-start processes, as the other tests do):
  - Test 1 (red, then green): a lesson whose `source.words` holds U+2028, U+2029 and U+0085 is saved with escapes on one line, and the next session start and `nsit list` show the rule. I fixed `dump` in `solution/lib/nsit/lesson.py` (new `_json` helper that writes the three characters as escapes).
  - Test 2 (red, then green): a file written the old way, with raw separators in `rule`, `source.words` and a hand-added key, loads whole and is rewritten with escapes. I fixed `parse` to split on `"\n"` only.
  - Test 3 (a guard, green from the start): a file with CRLF line endings still loads.
- I ran `./check` (no FAIL; two WARNs about the work log that were there before) and the whole suite: 436 tests, all pass.
- I left `drafts.py` alone, as agreed (only `lesson.py`); drafts are read with the fixed `parse`.
- I started the code-review skill and launched two sub-agents (a standards review and a spec review). I do not have their results yet, so I do not know what they found.
- I have not committed anything yet.

## Files changed

- solution/lib/nsit/lesson.py
- tests/test_record_and_recall.py

## Where it stands

Not finished: waiting for the two review agents, then I will act on what they report, commit to the branch, and (per CLAUDE.md) merge into `main` and close #21 only when `./check` is green and the review is done.
