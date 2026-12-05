---
name: record-lesson
description: Record a project lesson with `nsit add` so the person never has to say it twice. Use in the same turn the person states a decision, convention, correction or temporary rule meant to outlast the current task ("we use pnpm here", "keep money as integer cents", "no, use make test", "leave that page alone until the redesign is merged"), or after a failed command when you find the way that works.
---

# Record a lesson

A **lesson** is something this project should remember after this session: a decision, a convention, a correction of how you work, a temporary rule, or the working way to run a command that failed. The plugin keeps each lesson as a file in `.claude/nsit/lessons/` and brings it back in later sessions where it applies.

Record it **in the same turn** the person says it, before or alongside the task they asked for. Don't ask permission and don't announce it at length: a short "Noted as a lesson." is enough.

## What counts

Record:

- decisions and conventions: "we use pnpm here, npm rewrites the lockfile";
- corrections: "no, run tests with `make test`, not `npm test`";
- temporary rules: "don't touch `src/legacy/` until the migration is merged";
- why a habit exists: "money is integer cents, floats bit us in invoices".

Don't record:

- one-off requests for the current task: "don't worry about the tests for now", "make this one blue";
- things the code or `CLAUDE.md` already says;
- secret values: keys, tokens, passwords, `.env` contents, `NAME=value` lines. Refer to the secret ("the API key in `.env`", "the DB password"), never copy it into any field, and never read session transcripts to find it.

## How

Run exactly this shape: `nsit add`, a quoted heredoc, and nothing else in the same command (no `;`, `&&` or pipes), so it runs without a permission prompt.

```bash
nsit add <<'EOF'
{"rule": "Use pnpm, never npm, to install or add packages.",
 "why": "npm rewrites pnpm-lock.yaml and breaks CI.",
 "source": {"by": "user", "words": "btw we use pnpm here, npm rewrites the lockfile"},
 "scope": {"commands": ["^npm (i|install|add)\\b"], "tasks": ["dependencies", "install"]}}
EOF
```

If the shell says `nsit` is not found, don't work around it: tell the person the plugin's `bin/` folder is not on the PATH.

Fields:

- `rule` (required): one sentence, an instruction you could follow without context.
- `why` (required): one sentence on the reason, so edge cases can be judged.
- `source` (required): `{"by": "user", "words": "<their exact words>"}`, quoting the part of their message that states the lesson. Use `"by": "failure"` for a lesson learned from a failed command. Session and time are filled in by the plugin.
- `scope` (required): where it applies. Prefer the narrowest scope that is true:
  - `"paths"`: globs, e.g. `["src/billing/**"]`;
  - `"commands"`: regexes matched against Bash commands, e.g. `["^npm "]`;
  - `"tasks"`: 2 to 5 lowercase keywords for when the person's message is about it, e.g. `["checkout", "cart"]`;
  - `{"always": true}` only for a rule that truly applies everywhere in the project. Always-on lessons are shown at every session start, so keep them few.
- `until` (optional): when it stops applying, as text (`"until the redesign is merged"`).
- `target` and `polarity` (optional, together): when the rule is about one thing an action can be checked for, name it as a literal text and say `"forbid"` (it must not appear in the change or command) or `"require"` (it must appear). Example: `"target": "--no-verify", "polarity": "forbid"`. Judge the wording of a rule that is about a path or a command by the path or command alone: no target needed.

### Enforcement

- A rule that keeps getting broken is enforced harder: the plugin counts every action that breaks it (a command that matches its `scope.commands`, an edit to a file under its `scope.paths` when the rule is to leave them alone or its target is broken) and every time the person says it again. At the second violation the lesson moves to **block**: the action is refused every time, not once.
- A rule the person states with "never" or "must not" starts in block when the plugin can check it: its `scope.commands` names the command it is about (an action matching it counts as breaking it, so for "use X, not Y" scope the regex to Y), or it has a target and polarity, or its `scope.paths` name files to leave alone ("do not change files in ..."). Otherwise it starts in gate: the plugin only blocks what it can check.
- If the person says something again that a lesson already holds, the plugin tells you which lesson. Follow it, and don't record it a second time (`nsit skip --reason "already a lesson"`).
- When an action is refused as breaking a block lesson, don't retry it or look for a way around: do it the way the lesson says, or tell the person what stops you.

If `nsit add` refuses, it says what is missing. Fix the JSON and run it again in the same turn. A refusal that says a field "still looks like a secret" means a path, command, task or anchor holds one: describe it instead ("the deploy key file"). Anything secret-looking in `rule`, `why` or `words` is replaced by `[REDACTED:<kind>]` before it is kept.

## Examples

The person: "keep money as integer cents everywhere, floats bit us in invoices. now add a discount() helper"

```bash
nsit add <<'EOF'
{"rule": "Keep money amounts as integer cents, never floats.",
 "why": "Float rounding put wrong totals on invoices.",
 "source": {"by": "user", "words": "keep money as integer cents everywhere, floats bit us in invoices"},
 "scope": {"always": true}}
EOF
```

The person: "leave src/pages/pricing alone until the redesign PR is merged"

```bash
nsit add <<'EOF'
{"rule": "Do not change files in src/pages/pricing/.",
 "why": "The pricing redesign is rewriting that page in a separate branch.",
 "source": {"by": "user", "words": "leave src/pages/pricing alone until the redesign PR is merged"},
 "scope": {"paths": ["src/pages/pricing/**"]},
 "until": "the pricing redesign PR is merged"}
EOF
```

`nsit list` shows the active lessons and the drafts.

## When a command failed

The plugin keeps every failed Bash command (the command and its first error line, redacted) as a numbered failure, `F-0001`. It asks you for a lesson only in three cases: a similar command worked after the failure, the same failure came back in a later session, or the person corrected how that command is run. The note names the failure and shows the evidence. If it is a lasting fact about this project (the real test command, a flag it needs, a service that has to be up), record it. If it was a one-off (a typo, a flaky network), carry on and say nothing.

```bash
nsit add <<'EOF'
{"rule": "Run the tests with pnpm vitest run, not npm test.",
 "why": "The project has no npm test script.",
 "source": {"by": "failure"},
 "scope": {"commands": ["^npm test( |$)"]},
 "from_failure": "F-0001"}
EOF
```

- `"from_failure"` is the id from the note. The plugin copies the failing command, its error line and the command that worked into the lesson as its evidence, so don't copy them yourself.
- A lesson with `"by": "failure"` needs `from_failure` and a `scope.commands` regex that matches the failing command. The note suggests one.
- When the person corrected the command, record their words as usual (`"by": "user"`) and add `"from_failure"` too, so the failure stays as evidence.
- Later, a failure of a covered command shows the lesson next to its error. In gate mode the first run of the command is refused with the lesson, and running it again is allowed.

## When the plugin flags the person's message

- A message that looks like a lesson comes with a note from the plugin. If it states something durable, record it with `nsit add` in the same turn. If it was only a request for the task at hand ("don't touch the tests for now"), run `nsit skip --reason "one-off request for this task"`. It prints nothing. Then carry on, and never mention the note, the skip or the plugin in your reply to the person.
- If you end your reply without recording or skipping, the plugin sends you back once. Do one of the two, and still say nothing about it.
- A **draft** is a flagged remark that was never recorded. Drafts are listed at session start. For each: if it is durable, record it with `nsit add` and put `"from_draft": "D-0001"` in the JSON (the draft is then removed). If it is not, run `nsit discard D-0001`. Do this quietly, alongside the person's task.
