# Build #41: a deleted frontmatter line holds the lesson back

## Their words

- `yes`

## What I did

- I took "yes" as accepting my recommended answers to Q1-Q5: hold back when `status`, `mode`, `rule` or `scope` is missing; `scope: null` counts as missing; one term (**Unreadable**) with different wording for a missing line; a file named `L-<number>-*.md` with no `id` line is named, other files stay silent; file the issue first.
- I opened issue #41 (label `bug`) with `gh issue create` and branched `feature/41-missing-lines` off `main`.
- I wrote the tests first (8 failed as expected; the six "harmless" deletions already passed), then changed `lesson.py` (`missing()`), `store.py` (problems are now `(key, kind)` pairs), `render.py`, `hooks.py` and `cli.py`.
- I replaced one #36 test (a file with no `id` line is ignored) with two: a non-lesson file stays silent, an `L-<number>-` file without an `id` line is named. That reverses the #36 decision we agreed to reverse.
- I updated the `GLOSSARY.md` entry for **Unreadable** and the README section on editing by hand.
- I ran the full suite (567 tests OK, 12 expected failures, none new) and `./check` (no FAIL; the same two `.worklog/` WARNs as before).
- I committed on the branch, including the earlier `followup-missing-lines-grill` entry. I did not merge or close #41.

## Files changed

`solution/lib/nsit/lesson.py`, `store.py`, `render.py`, `hooks.py`, `cli.py`, `tests/test_edge_cases.py`, `GLOSSARY.md`, `README.md`, and two work-log entries.

## Where it stands

Built and green on `feature/41-missing-lines`; not reviewed, merged or closed. Waiting for them to say "merge".
