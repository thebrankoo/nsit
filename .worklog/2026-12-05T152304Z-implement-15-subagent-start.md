# Implement #15: subagents get the always-on lessons

## Their words

- `/mattpocock-skills:implement issue 15`

## What I did

- Read issue #15 (Agent Brief) and the hook code, then wrote the tests first (`tests/test_subagent_start.py`, 28 tests, plus a `subagent_start` call in the harness).
- Added a `SubagentStart` hook entry (no matcher) and a handler in `hooks.py`. It is read-only: it lists active always-on lessons, leaves out any lesson whose text would change under redaction or is refused, and prints nothing if none are left.
- Split the session-start renderer in `render.py` into one shared `_digest`, so both events use the same 8-line / 1,500-character limits and the same "…and N more" line.
- Wrote the live scenario `tests/live/subagent-always-on/` and ran it once with real Claude: the `SubagentStart` hook fired, and the subagent, whose prompt did not hold the rule, quoted the always-on lesson back. The control run with no lesson showed none. So `additionalContext` does land in the subagent.
- Updated the README (and the hook list) and edited story 26 of the spec, issue #1, with `gh issue edit`. GLOSSARY.md already had the new wording from the triage session; I committed it.
- Ran the code-review skill. Two helper agents reviewed (standards, spec) and reported back; I did not review it myself beyond reading their reports. I acted on what they found: stale "session start only" wording in the record-lesson skill, `nsit list`, renderer text and a docstring; a shared `_is_active_always_on` filter; a helper rename in the tests; a test for a secret in a path.
- Full suite (404 tests) passes. `./check` has no FAIL; it still warns about uncommitted work-log entries and one older entry with a personal path (not mine).
- Two commits on `feature/15-subagents-always-on-lessons`. I did not merge or close the issue, and left the earlier uncommitted `CLAUDE.md` change, `verifier/` and older work-log entries alone.

## Files changed

`solution/hooks/hooks.json`, `solution/lib/nsit/hooks.py`, `solution/lib/nsit/render.py`, `solution/lib/nsit/cli.py`, `solution/lib/nsit/lesson.py`, `solution/skills/record-lesson/SKILL.md`, `README.md`, `GLOSSARY.md`, `tests/harness.py`, `tests/test_subagent_start.py`, `tests/live/subagent-always-on/run.sh`, `tests/live/subagent-always-on/summarize.py`; issue #1 body (story 26).

## Where it stands

Done and committed on the feature branch, reviewed, tests green. Not merged: the merge into `main` and closing #15 are the next step.
