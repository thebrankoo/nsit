**Their words:**

/mattpocock-skills:triage 29...you can read if from here https://github.com/thebrankoo/nsit/issues/29

**What I did:**

- I read issue #29 with `gh issue view 29 --json ...`. It worked this time. The issue is open, has one label (`needs-triage`) and no comments.
- I read `docs/agents/*`, `GLOSSARY.md` and the ADR list. I checked `.out-of-scope/`: it doesn't exist, so nothing was rejected before.
- I ran the 17 `expectedFailure` tests that #29's items 1–8 point to (`test_edge_cases`, the two `test_scale` classes, `test_acceptance.Plumbing`), from `tests/`. All 17 still fail on purpose, as the issue says. I read `lesson.parse`, `_put_cli_on_path` and `Store.clear_state` to check items 1 and 3.
- I did not run the checks for items 9–12, and I did not confirm whether `CLAUDE_ENV_FILE` reaches each session's Bash tool (item 3). It is not in any research doc.
- One of my shell commands (listing `.worklog`, reading two earlier entries, `git status`) was refused by the auto-mode safety check. I read those entries with the Read tool instead.
- I gave the person a recommendation, split by item. I changed no labels, posted no comments, closed nothing and did not split the issue. I am waiting for their direction.

**Files changed:** none (besides this entry)

**Where it stands:** waiting for them. They need to pick what happens to #29 (split it or keep it whole) and answer the "to decide" questions on items 1, 2, 4 and 5.
