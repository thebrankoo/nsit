**Their words:**

/mattpocock-skills:triage 18

**What I did:**

- I read issue #18 (an umbrella of 10 code-review findings, labelled needs-triage) and the tracker and label config. There is no `.out-of-scope/` folder, so nothing was rejected before.
- I checked each finding against the current `main` myself:
  - 1 (bare file name scope only matches at the root): reproduced, `path_in_scope('web/package.json', ['package.json'])` is False.
  - 2 (unpadded `until.date`): confirmed in the code, `_is_date` uses strptime and `ending.py:57` compares strings.
  - 3 (U+2028 splits a frontmatter line): reproduced, a rule with U+2028 is lost after `dump` then `parse`.
  - 4 (a variant of the fix counts as a violation): reproduced, `command_violates` is True for `npm test -- --run src/a.test.ts`.
  - 5, 6, 7 (extra saves, git calls, lesson re-reads): confirmed by reading the code; I did not measure the time.
  - 8 (2000-character cut, regexes with no time limit): confirmed by reading the code; I did not run a slow regex.
  - 9 (empty README): already fixed by #14, the README is 6.8 KB.
  - 10 (personal path and untracked work-log entries on main): still true; the path is in one earlier entry, and 15 entries are untracked.
- I gave a recommendation: split #18 into separate issues, then close #18. I posted nothing and changed no labels; I am waiting for the maintainer to decide.

**Files changed:** this entry only.

**Where it stands:** waiting for them. They need to approve the split and decide the two design questions (finding 4, finding 8) and how to handle finding 10.
