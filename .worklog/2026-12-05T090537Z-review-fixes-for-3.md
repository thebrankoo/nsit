# Review fixes for #3

## Their words

Nothing new from the person since the last entry. The spec helper agent's report arrived, and the standards report I had already relayed.

## What I did

- Both helper agents finished. They only reported; the fixes below are mine.
- The spec helper found these real problems, and I fixed them:
  - 100 KB of unbroken text took 7 s in the redactor, because the URL pattern was quadratic. That would stall the prompt hook. I reproduced it, fixed it and added a speed test.
  - Missed: "the password is hunter2", short `password: s3cret!`, 32-hex tokens, `Authorization: Basic ...`, `curl -u user:pass`, a zero-width character inside a key, and a key wrapped onto a second line.
  - Over-redacted: plain settings like `PYTEST_ADDOPTS=-x` and `API_URL=https://...`, and camelCase identifiers like `getUserAccountById2Fa4Test`.
- I did not fix these, on purpose:
  - Look-alike Greek letters in a key.
  - SSH public keys, which are not secret.
  - Lowercase `key=sort_order`, which is still redacted.
- From the standards review I made these changes:
  - `nsit add` now cleans once; `write_lesson` returns the cleaned lesson.
  - `guard` is now the single check function.
  - A prompt that can't be made safe is dropped from the turn instead of losing the whole turn.
  - I fixed three stale docstrings and the skill wording.
- I kept the scrub of hand-edited lessons, which the spec review called scope creep. Lessons on disk reach Claude's context, so I think it belongs here.
- I kept the test that greps the plugin source for `transcript_path`, even though the standards review called it borderline. It is the only check that covers the CLI too.
- All 51 tests pass. `./check` passes except the empty README (#14). I committed the fixes on the branch.

## Files changed

- solution/lib/nsit/redact.py
- solution/lib/nsit/store.py
- solution/lib/nsit/cli.py
- solution/lib/nsit/hooks.py
- solution/skills/record-lesson/SKILL.md
- tests/test_secrets.py

## Where it stands

Done on `feature/3-never-keep-a-secret`, committed, not merged into `main`. Waiting for them to say whether to merge it.
