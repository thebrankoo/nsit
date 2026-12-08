# README rewrite

## Their words

now update readme file with nice and readable format in simple and techical english

## What I did

I read the old `README.md`, the `check` script, the plugin help text and the tests that read the README. Then I rewrote `README.md` in a clearer layout: an "In short" section, "How it works" (catch, show, enforce, tidy), install, a commands table, the table of what is written, working with lessons, safety and privacy, size limits, and a develop-and-test section. I kept every fact from the old text and used plain sentences and tables. I kept the parts the tests check: the install line, the hook names in backticks, the `.claude/nsit/` file table and the model-call wording. I ran `test_acceptance` and `test_background_judge` (63 tests, all passed) and `./check` (no FAIL; one WARN about old work-log entries with personal paths, not from this change).

In the model-call section I dropped the old claim that the judge "has no tools" and kept only what the command line shows. Open issue #51 says MCP servers may not be covered by those flags. I read that issue; I did not test it.

I did not commit, branch or open an issue: the request had no issue number, and nothing asked me to commit.

## Files changed

- `README.md`

## Where it stands

Done, but not committed: the change is in the working tree on `main`.
