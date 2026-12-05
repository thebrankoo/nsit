# Implement #21: fixed and committed, merge into main waiting

## Their words

No new message from the person. This turn was triggered by the spec-review helper agent's report.

## What I did

- The spec-review agent (a helper I started) reported that the change matches the spec. It found two gaps: no direct `dump`-then-`parse` test (the tests here only drive processes, never import internals, so I kept the agreed seam; the old-file test covers the rewrite), and `drafts.dump` still writes the three characters raw (outside the agreed scope; drafts are read back correctly by the fixed `parse`). It also noted that a file using a lone `\r` as its line break no longer parses, which it judged acceptable.
- I applied the standards-review notes: moved the long comment above the `split`, renamed `_json` to `_one_line_json`, made `_LINE_BREAKS` private, shortened two test lines, and replaced three `.replace` calls in the test with a loop.
- I ran the whole suite (436 tests, all pass) and `./check` (no FAIL; two WARNs about the work log that were there before).
- I committed to `feature/21-u2028-in-lesson` (696a557) with the code, the tests and this chat's earlier work-log entries.
- I tried to merge into `main`. It failed: `main` is checked out in another worktree (`/Users/branko/Projects/nsit-19`). My command then went on and closed #21 anyway. That was my mistake: the merge had not happened. I reopened #21 with a comment saying so.
- A dry-run merge (`git merge-tree`) shows `main` (now at 67df0cf, with #19 merged) and my branch merge without conflicts. I have not run the tests on the merged result.
- I did not touch the other worktree.

## Files changed

- solution/lib/nsit/lesson.py
- tests/test_record_and_recall.py
- this entry

## Where it stands

Waiting for the person: #21 is reopened. The fix is committed on the branch but not in `main`. The merge has to be done where `main` is checked out (`nsit-19`), or that worktree has to free `main` first. I need the person to say how to proceed.
