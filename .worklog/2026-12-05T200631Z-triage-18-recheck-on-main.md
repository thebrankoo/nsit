**Their words:**

/mattpocock-skills:triage triage 18 against main and check what's valid and whats not

**What I did:**

- I read issue #18 again (10 code-review findings, labelled needs-triage, no comments) and my earlier triage entry. #15 and #16 had merged since then, so I checked every finding again on the current `main`.
- I ran the behaviour myself where I could:
  - 1: reproduced. `path_in_scope('web/package.json', ['package.json'])` is False; `*.sql` works.
  - 2: reproduced, but the issue gets the effect wrong. `2026-12-5` is accepted and the lesson ends on 2027-01-01, not a day late. `2026-2-1` ends then too, not never.
  - 3: reproduced. A rule with U+2028 is written raw by `lesson.dump`, and `lesson.parse` drops `rule` entirely.
  - 4: reproduced. `npm test -- --run src/a.test.ts` counts as a violation when `npm test -- --run` is the fix.
  - 5, 6, 7: confirmed by reading the code. `fixed_by` always locks and saves; `_branch_merged` runs up to 4 git calls per lesson; hooks load the lessons 2 to 3 times. I did not measure any of this.
  - 8: reproduced both parts. A forbidden command after character 2000 is not matched. The regex `(a+)+$` takes 2 s on 25 characters and doubles with each one more.
  - 9: no longer valid. README.md has 58 lines and `./check` passes it.
  - 10: still true. `./check` warns about the personal path in one entry, and 23 entries are not committed. Fixing the path means editing an earlier entry, which the work-log rule forbids.
- I posted nothing and changed no labels. I gave the maintainer a recommendation and am waiting.

**Files changed:** this entry only.

**Where it stands:** waiting for them. They need to approve splitting #18 into issues, decide the design questions on 4 and 8, and decide how to handle 10.
