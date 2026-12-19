# Only the person lifts a gate or block lesson

A **block** lesson refuses an action every time, and a **gate** lesson refuses the first action in its scope until it has been seen. Both only hold if Claude can't turn them off. It could: `nsit end` ended any active lesson, `nsit add --update` could rewrite a block lesson's scope to match nothing, and `nsit add --supersedes` archived it. All three are auto-approved, and the standing instruction told Claude it may end lessons. A probe lifted a `--no-verify` block both ways, and the commit then went through. Evidence: `docs/research/security-tests.md` (S3) and issue #44.

The decision:

- **The CLI refuses, when Claude runs it.** Claude Code sets `CLAUDECODE=1` in the environment of the commands its Bash tool runs. With it set, `nsit end`, `nsit add --update` and `nsit add --supersedes` refuse a gate or block lesson: exit 2, the lesson and the log are left alone. One gate or block id anywhere in a `--supersedes` list refuses the whole command. The refusal tells Claude to tell the person why, and how they can lift it, with the command in its reply even when they asked for a short one, and that `nsit skip` is no answer (#69).
- **Whatever the command changes counts.** There is no "does this weaken it" check: a reworded rule, a new scope and an archived lesson are all refused alike. Saying the same gate or block lesson again (a duplicate, which `nsit add` would otherwise rewrite in place) leaves it as it is and says so.
- **A refused lift is kept as a pending lift** (#75). The refusal also writes the lesson's id, rule, mode, what Claude was asked to do, the person's words (redacted and clipped), the time and the session to `.claude/nsit/lifts.json`. That file is gitignored, and nothing goes to `log.jsonl` or the lesson file. Every session start names each pending lift to Claude (with the command the person runs) and to the person (as the `systemMessage`). The lift is dropped when the person ends, updates or supersedes the lesson with `nsit`, and at session start when the lesson is no longer an active or stale gate or block lesson with the same rule. This is because Claude answered a refused change with "ok" and the person never learned of it: in the verifier run `replace-conflict` (`verifier/runs/20261208T183144Z-replace-conflict`), the old block lesson stayed active (`archived 0`) and Claude's reply did not give the command.
- **The person lifts it** from their own terminal (`nsit end <id> --because "…"`, no `CLAUDECODE`), or by editing or deleting the lesson file. `nsit end` records `by: "person"` then, and `by: "claude"` when Claude ends a remind lesson.
- **Remind lessons stay free.** Claude ends, updates and supersedes them as before. The standing instruction now lets Claude end only remind lessons, and asks it to tell the person when a gate or block lesson's end condition has come true.
- **The hook stays as it is.** It still answers `allow` for an exact `nsit` call (#43). The check sits in the CLI, so it also covers `bash -c "nsit …"` and other wrappers the hook can't recognise, and it doesn't depend on how a hook's `deny` or `ask` behaves in `bypassPermissions`, which isn't documented.

## Considered Options

- **Deny or ask from the PreToolUse hook**: rejected. It sees only the command text, so a wrapper gets past it, and its effect under `bypassPermissions` is undocumented.
- **Allow changes that don't weaken the lesson** (a reworded rule, a wider scope): rejected. Telling a stronger lesson from a weaker one is a judgement the plugin can't make safely.
- **Protecting only block lessons**: rejected. A gate is the person's rule too, and lifting it is the first step to breaking it.

## Consequences

Only the plugin's own route is covered. Claude editing the lesson file directly, or getting around the plugin on purpose (`env -u CLAUDECODE nsit …`), is left to Claude Code's own permissions (`.claude/` is a protected path) and to the person's review of the diff. `CLAUDECODE` is not a documented contract: if Claude Code stops setting it, Claude is treated as the person again, and the tests that run the CLI with and without it are where that would show. Whether a command the person types with `!` in Claude Code gets `CLAUDECODE=1` too is not settled; if it does, the person lifts a lesson from a separate terminal or by editing the file.
