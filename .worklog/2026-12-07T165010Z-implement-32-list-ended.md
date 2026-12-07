**Their words:**

/mattpocock-skills:implement 32

**What I did:**

- I fetched issue #32 ("`nsit list` leaves out ended lessons") and made branch `feature/32-list-ended-lessons` off `main`.
- I wrote the tests first in `tests/test_edge_cases.py` (`Listing`). I removed the `expectedFailure` marker and added tests for the reason, superseded lessons, newest-first order, the cap of 10 with a count line, an empty archive and the line clip. They failed as expected.
- I added `Store.archived()`, which reads the archive newest first. I also added an "Ended" section at the end of `nsit list` (`LIST_ENDED = 10`).
- Four older tests said an ended lesson is not in `nsit list` at all. I changed them to check only the part above the Ended section.
- I updated the `nsit help` text, the record-lesson skill, the README, and story 75 and gap 7 in `tests/ACCEPTANCE.md`.
- I ran the full suite. The first run had one failure, in `test_acceptance`, which was one of those older tests. I fixed it and ran the four affected test files again: 151 tests passed, with 4 expected failures. `./check` has no FAIL and 2 WARN, both about earlier work-log entries.
- I committed `e6c321e` and started two helper agents to review the change: one against the repo's standards, one against the issue. Their results are not in yet.

**Files changed:**

README.md, solution/lib/nsit/cli.py, solution/lib/nsit/store.py, solution/skills/record-lesson/SKILL.md, tests/ACCEPTANCE.md, tests/test_acceptance.py, tests/test_conflicts.py, tests/test_edge_cases.py, tests/test_end_conditions.py

**Where it stands:**

Not finished. The two reviews are still running. The branch is not merged and #32 is still open.
