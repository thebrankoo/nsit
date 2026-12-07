# CLAUDE_ENV_FILE is per session

Question (#40): when a `SessionStart` hook writes `export NSIT_SESSION=<session_id>` to `CLAUDE_ENV_FILE`, does that line reach only that session's Bash tool, or every session open in the same project?

## Finding

Each session gets its own env file. Claude Code keeps it at

    ~/.claude/session-env/<session_id>/sessionstart-hook-1.sh

and sources it before each command of that session's Bash tool.

Seen on 2026-12-07 (Claude Code on macOS, plugin 0.1.0 installed):

- `~/.claude/session-env/` held 403 folders, one per session id.
- Two sessions open at the same time each had their own folder (`24140da7-…` and `33ee26bd-…`), each with one `sessionstart-hook-1.sh` holding the plugin's `export PATH=…/never-say-it-twice/0.1.0/bin:"$PATH"` line.
- The Bash tool of session `24140da7-…` (its id is also the name of its scratchpad folder) had that `bin/` on its `PATH`: the line written by that session's `SessionStart` was applied.

So `export NSIT_SESSION=<session_id>` written by one session's `SessionStart` is seen only by that session's Bash tool, and `nsit add` run there reads `.claude/nsit/.state/<session_id>/turn.json`.

## When it is missing

`NSIT_SESSION` is unset when the CLI runs in the person's own terminal, or if Claude Code does not apply the env file. The CLI then takes the turn the newest session saved (the behaviour before #40). It never fails for want of it.

## Still to check by hand

Before the merge of #40: two terminals in one folder with `./try-plugin`, a remark in each, `nsit add` in the first after the second spoke. The lesson must carry the first session's id and words. The automated version is `TwoSessionsInOneProject` in `tests/test_edge_cases.py` (two sessions, two env files, `nsit add` run after sourcing its own file).
