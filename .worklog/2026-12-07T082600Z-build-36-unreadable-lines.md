# Build #36: a line the plugin can't read holds the lesson back

## Their words

- `go`

## What I did

- I created `feature/36-unreadable-hand-edits` off `main` and wrote the tests first (15 failed as expected): removed `expectedFailure` from the five `HandEdits` tests and added 13 new ones (not injected/gated/blocked, session start names every bad key in context and `systemMessage`, bytes unchanged, applies again when fixed, `nsit list`, `nsit end` refuses, unreadable `id` line named by file name, no-id file still silent, unknown `mode`/`status`, block-style YAML, a word where an object belongs).
- I changed the parser (`lesson.read` returns the frontmatter and the unreadable keys; `parse` stays as a thin wrapper), the store (`lessons()` hides unreadable lessons, new `unreadable()` lists them), session start (a line for Claude and a `systemMessage` for the person), `nsit list` (an "Unreadable" section) and `nsit end` (refuses).
- Two small additions beyond what we settled, both needed so a hand edit can't crash a hook or widen a lesson: a value written over several lines (YAML block style) is unreadable, and `scope`, `source`, `until`, `evidence`, `ended` and `stale` must be an object or null, else unreadable (so `scope: src/billing` is held back instead of crashing every hook).
- I pointed the "read once" tests (#23) at `lesson.read`, since the store no longer calls `lesson.parse`.
- I added **Unreadable** to `GLOSSARY.md` and a "Editing a lesson by hand" section to the README.
- I ran the full suite (561 tests, OK, 12 expected failures, none new) and `./check` (no FAIL; the two WARNs about `.worklog/` were there before).
- I committed on the branch. I have not merged to `main` or closed #36.

## Files changed

`solution/lib/nsit/lesson.py`, `store.py`, `hooks.py`, `cli.py`, `render.py`, `tests/test_edge_cases.py`, `tests/test_lessons_read_once.py`, `GLOSSARY.md`, `README.md`, and the `grill-36` and this work-log entries.

## Where it stands

Built and green on `feature/36-unreadable-hand-edits`; not reviewed and not merged. Waiting for them: say "merge" and I will review the diff once more, merge with `--no-ff` and close #36.
