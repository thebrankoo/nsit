# Implement #64, review started

## Their words

/mattpocock-skills:implement 64

## What I did

I fetched issue #64 ("a later success is offered as the fix only for the same kind of command") and its triage brief, and made the branch `feature/64-similar-commands` off `main`.
I wrote `tests/test_similar_commands.py` first and saw it fail. Then I added a quote-aware `command_words` to `solution/lib/nsit/scope.py` and used it in `command_hint`. In `solution/lib/nsit/failures.py` I replaced the shared-word `similar` with a program-and-subcommand comparison. npm, pnpm, yarn and npx count as one program, and only gh, docker, kubectl, aws, gcloud, az, heroku and helm compare a second argument.
I ran the full suite (714 tests, all OK) and `./check` (no FAIL; 2 WARN, about uncommitted and personal-path worklog entries from earlier work). I committed as e3563e0.
I started two review helper agents (Standards and Spec) through the code-review skill. I have not seen their results yet.

## Files changed

solution/lib/nsit/failures.py, solution/lib/nsit/scope.py, tests/test_similar_commands.py

## Where it stands

Not finished: waiting for the two reviews. After that I fix what they find, merge into `main` with `--no-ff` and close #64.
