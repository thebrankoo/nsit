# Implement #3: never keep a secret

## Their words

- /mattpocock-skills:implement implement #3 in separate branch

## What I did

- I read issue #3 and the plugin code, then made the branch `feature/3-never-keep-a-secret` from `main`.
- I worked test first through the two existing entry points (the `nsit` CLI and the hook dispatcher) and wrote the tests in `tests/test_secrets.py`. I took those seams from the repo's own harness and did not ask you to confirm them.
- I wrote `solution/lib/nsit/redact.py`. It replaces matches with `[REDACTED:<kind>]` for:
  - the organisers' regexes;
  - `NAME=value` lines;
  - pasted `.env` contents;
  - random-looking tokens;
  - a few extra shapes (JWT, Stripe and Google keys).
- `nsit add` redacts the free text (rule, why, quote, until text). A secret in a path, command or anchor is refused instead, with the field named.
- The store's lesson, log and turn-state writers redact and check again before writing.
- Lessons already on disk are scrubbed at session start. One that can't be scrubbed is left out of the digest, with a warning line to Claude.
- No code reads the transcript file. A test checks this with a pipe that would hang any reader.
- I updated the record-lesson skill text and added ADR 0005.
- The full suite passes (50 tests). `./check` passes except the README, which is empty on `main` and belongs to #14.
- I committed this as be1dc28 on the branch.
- I started two helper agents for the code review, one on standards and one on the spec. They are still running and I have not seen their results.

## Files changed

- solution/lib/nsit/redact.py (new)
- solution/lib/nsit/store.py
- solution/lib/nsit/cli.py
- solution/lib/nsit/hooks.py
- solution/lib/nsit/lesson.py
- solution/skills/record-lesson/SKILL.md
- tests/test_secrets.py (new)
- docs/adr/0005-redact-free-text-refuse-identifiers.md (new)

## Where it stands

Built and committed on `feature/3-never-keep-a-secret`. Not finished: the code review is waiting on the two helper agents. Not merged into `main`.
