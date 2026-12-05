# Standards review of #21 is back; spec review still running

## Their words

No new message from the person. This turn was triggered by a report from the standards-review helper agent.

## What I did

- The standards-review agent (a helper I started) reported. It said it found no hard violations of CLAUDE.md, GLOSSARY.md or the ADRs. It listed style and smell notes: three new lines are over about 120 columns (the `parse` comment in `lesson.py` and two lines in the new test), the three `.replace(...)` calls in the test's `old_file` repeat the separator list, `_json` is a vague name, and `LINE_BREAKS` could be private. It also said it had not checked whether any reader splits `log.jsonl` with `splitlines()`; that is outside this diff.
- I have not acted on any of it yet. I am waiting for the spec-review agent so that I do not edit files while it is reading and running tests.
- I have not committed anything.

## Files changed

none (only this entry)

## Where it stands

Not finished: waiting for the spec-review agent. Then I will apply the small style fixes that are worth it, re-run the tests, commit to `feature/21-u2028-in-lesson`, and merge and close #21 only if `./check` is green.
