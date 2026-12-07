# Only typed messages teach: tell them by `source`, then wrapper text, then scheduled prompts

`UserPromptSubmit` fires for every turn, not only for what the person typed: a background agent reporting back, another session's message, a message after a usage limit, a channel message, a scheduled task or `/loop` run. A lesson, draft or repeated correction taken from one of those would credit the person with words they never said, and a `/loop 5m "never push to main"` would count a violation on every run. The payload has the same 7 keys for all of them, so the plugin decides from the text and from what it kept. Evidence: `docs/research/message-sources.md` (Claude Code 2.1.319 and 2.1.337).

The checks run in this order, and the first one that answers wins:

1. **The payload's `source` field.** Claude Code's own schema for the hook input declares it (`user`, `sdk`, `system`, `loop_wakeup`, `schedule_wakeup`, `poll_event`) and says payloads may omit it while it rolls out. Today it is left out. `user` and `sdk` mean typed, the others not; a missing field or another value gives no answer. **This becomes the main signal once Claude Code sends it**, with no change in the plugin.
2. **A known wrapper** at the very start of the prompt (after leading whitespace, case-sensitive): `<task-notification>`, `Another Claude session sent a message:` (also `... while you were working:`), `A peer session sent a message while you were working:`, `<agent-message `, `<cross-session-message `, `<channel source=`, `Activity was observed in the bound conversation`, `Your claude.ai usage limit has reset.`, `Your claude.ai usage is available again`.
3. **A scheduled prompt of this session.** A scheduled run arrives as its stored prompt with no wrapper. Every `Stop` keeps SHA-256 hashes (whitespace stripped, never the text) of the documented `session_crons[].prompt`, replacing that session's list; a `Stop` without the field leaves the list. A prompt whose hash is in the list is a scheduled run. Claude Code cuts the field at 1000 characters, so a stored prompt of 1000 characters matches any prompt whose first 1000 characters hash the same. The hashes are kept in the session's own folder (`.state/<session_id>/crons.json`, #40); they survive compaction and any other start of that session clears them. The hash file is the one thing in `.state/` that does not go through `redact.guard` (ADR 0005): a hex SHA-256 looks like a token to it, and the file holds nothing else. The skip record does go through it, and its ids are limited to a short set of characters.

**When in doubt it is typed.** The signals are undocumented or incomplete, and a missed lesson is worse than a rare wrong source. Hooks never raise and never block.

A message that was not typed gets the task-scoped lessons that match its text and nothing else: it is not saved as the turn, does not flush the pending typed turn's draft or clear its verdict, gets no nudge, no judge, no repeated-correction count and no send-back at its own `Stop` (that `Stop` carries another `prompt_id` than the typed turn). Each skip adds a line (`time`, `session_id`, `prompt_id`, kind, signal; never the text) to `.claude/nsit/.state/skipped.jsonl`, shared by every session and kept to its newest 200 lines (#40).

Not covered, so typed as today: a bare `/loop` with the default prompt, cloud and desktop scheduled tasks, tasks restored by `--resume` before the first `Stop`, and a person who types a scheduled prompt word for word.

## Considered Options

- **The transcript's `origin.kind` at `UserPromptSubmit`**: rejected. The entry for the prompt is not written yet when the hook runs, and ADR 0005 keeps transcripts closed.
- **Re-checking the transcript at `Stop`**: rejected. Too late for the nudge, the judge and the violation, and against ADR 0005.
- **A JavaScript mod that reads the prompt's origin and hands it to the hook**: rejected. The origin on the mod event is undocumented, a mod can be switched off, and it is not known to be accepted for the hand-in.
- **Wrappers alone**: rejected. They miss `/loop` and other scheduled runs, which arrive with no wrapper.
