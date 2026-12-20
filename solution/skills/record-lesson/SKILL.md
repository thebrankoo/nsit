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

- `rule` (required): one sentence, an instruction you could follow without context. At most 300 characters.
- `why` (required): the person's own reason, in one sentence, so edge cases can be judged. If they gave none, write `"not stated"`. Never write a reason for them: a made-up one sits next to their words as if they said it. At most 600 characters.
- `source` (required): `{"by": "user", "words": "<their exact words>"}`, quoting the part of their message that states the lesson. Use `"by": "failure"` for a lesson learned from a failed command. Session and time are filled in by the plugin. Your quote is kept to 600 characters.
- `scope` (required): where it applies. Prefer the narrowest scope that is true:
  - `"paths"`: globs, e.g. `["src/billing/**"]`; a name with no slash (`package.json`, `migrations`) matches in any folder, and `/package.json` is only the root one;
  - `"commands"`: regexes matched against Bash commands, e.g. `["^npm "]`;
  - `"tasks"`: 2 to 5 lowercase keywords for when the person's message is about it, e.g. `["checkout", "cart"]`;
  - `{"always": true}` only for a rule that truly applies everywhere in the project. Always-on lessons are shown at every session start and to every subagent when it starts, so keep them few.
- `until` (optional): when it stops applying. Prefer a kind the plugin checks itself; it ends the lesson for you, at session start and after `git merge`, `pull` or `checkout`:
  - `{"kind": "branch_merged", "branch": "feature/redesign"}`: the branch is merged into the checked-out branch or into the main line (`main`, `master`, or `origin/HEAD`);
  - `{"kind": "date", "date": "2026-12-24"}`: that day has come (UTC);
  - `{"kind": "path_exists", "path": "docs/migration-done.md"}` or `{"kind": "path_missing", "path": "src/legacy"}`: a path inside the project appears or goes away;
  - plain text (`"until the vendor confirms the API freeze"`) for what only you can judge. It is shown with the lesson, and you end the lesson yourself when it is true (below).
  A condition that already holds is refused: the lesson would end at once.
- `anchors` (optional): the files or folders the rule is about when `scope` does not name them (a command-scoped or task-scoped rule about `package.json`, `src/billing/`), as project-relative paths. Paths in `scope.paths` are anchors already. When code moves, the plugin follows git's rename history and rewrites the anchors and the scope; when a path is deleted with no rename, the lesson is marked **stale** and not applied, and the next session start says so.
- `target` and `polarity` (optional): when the rule is about one checkable thing, name it (`"target": "package manager"`) and say whether the rule forbids or requires it (`"polarity": "forbid"` or `"require"`). Two rules about the same target in overlapping scopes are then known to conflict. To have the plugin check actions against the rule, name the target as a literal text that shows up in a change or command (`"target": "--no-verify", "polarity": "forbid"`; a `"require"` is checked on commands only): see Enforcement.

### Enforcement


- A rule that keeps getting broken is enforced harder: the plugin counts every action that breaks it (a command that matches its `scope.commands` when the rule forbids that command, an edit to a file under its `scope.paths` when the rule is to leave them alone or its target is broken) and every time the person says it again. At the second violation the lesson moves to **block**: the action is refused every time, not once.
- A rule the person states with "never" or "must not" in their own words (a "never" only in your rule text does not count) starts in block when the plugin can check it: its `scope.commands` names the command it is about (an action matching it counts as breaking it only when the rule or the person's words forbid it: "not", "never", "don't", "avoid", "instead of"; so for "use X, not Y" scope the regex to Y), or it has a target and polarity, or its `scope.paths` name files to leave alone ("do not change files in ..."). A rule to leave the files in its `scope.paths` alone ("do not change files in ...", "leave it alone") starts in block even without "never": the first forbidden edit is refused. Otherwise it starts in gate: the plugin only blocks what it can check. A rule about what to do *after* a command ("after a merge, push main") can be scoped to that command: with no forbidding wording, the command only brings the lesson up and is never refused for it.
- If the person says something again that a lesson already holds, the plugin tells you which lesson. Follow it, and don't record it a second time (`nsit skip --reason "already a lesson"`).
- When an action is refused as breaking a block lesson, don't retry it or look for a way around: do it the way the lesson says, or tell the person what stops you.

Over-long text is refused, never cut: `until` 200 characters, `target` 80, `source.by` 40, at most 20 `scope.paths`, 10 `scope.commands` and 20 `anchors`, each entry 200. If `nsit add` refuses, it says what is missing or too long. Fix the JSON and run it again in the same turn. A refusal that says a field "still looks like a secret" means a path, command, task or anchor holds one: describe it instead ("the deploy key file"). Anything secret-looking in `rule`, `why` or `words` is replaced by `[REDACTED:<kind>]` before it is kept.

## When the plugin reports stale lessons or instructions

Session start, and the reply after an `mv` or `git mv`, may say that a lesson was repaired (its path moved), that a lesson is stale (its path is gone and git shows no rename), or that a line of `CLAUDE.md` or `.claude/rules/` names a path that moved or is gone. Pass it on to the person in a line. For a moved path in an instruction line, with their go-ahead, fix the path in that line; never add the lesson as a second copy. For a stale lesson, ask whether it still matters: if not, `nsit end <id> --because "<why>"`; if the path comes back, the lesson applies again by itself.

## When it may contradict or repeat a lesson

`nsit add` checks the active lessons first. If the new lesson may conflict with one, or repeat it, it refuses, writes nothing and lists the candidates:

```
nsit add: nothing was recorded. This lesson may conflict with, or repeat, a lesson that is already active:
  - L-0001 Use pnpm to install packages. [possible conflict: shares install, package; same scope]
```

Read the list, decide, and run the same command again with exactly one of these (the same `nsit add`, heredoc and all):

- `nsit add --supersedes L-0001 <<'EOF'`: the new lesson replaces the old one (the person changed their mind). The old one moves to the archive, linked from the new one. Repeat `--supersedes <id>` to replace several.
- `nsit add --update L-0001 <<'EOF'`: it is the same lesson, reworded or improved. L-0001 is rewritten with the new text and keeps its id.
- `nsit add --distinct <<'EOF'`: they do not conflict (another subject in the same scope): keep both.

Saying the same thing again is not a conflict: the same rule in the same scope just updates the existing lesson.


## When `CLAUDE.md` or `.claude/rules/` says the opposite

Lessons live only in `.claude/nsit/`: never add one to `CLAUDE.md` or `.claude/rules/`. If `nsit add` ends with "This instruction line may contradict the new lesson", fix that line in place as the `fix-instructions` skill says (Edit tool, the person approves it).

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

The person: "always store timestamps in UTC" (no reason given)

```bash
nsit add <<'EOF'
{"rule": "Store timestamps in UTC.",
 "why": "not stated",
 "source": {"by": "user", "words": "always store timestamps in UTC"},
 "scope": {"tasks": ["timestamps", "dates"]}}
EOF
```

`nsit list` shows the active lessons and the drafts, and last the ended and superseded ones (those no longer apply).

## Ending a lesson

The plugin ends a lesson whose `branch_merged`, `date`, `path_exists` or `path_missing` condition is met and tells you in the session ("These lessons ended"): stop following them, no action needed. A lesson shown with `Ends when: <text>` is yours to end: when that has come true (the person said so, or you saw it), run

```bash
nsit end L-0001 --because "the vendor confirmed the API freeze on the 5th"
```

It moves the lesson to `.claude/nsit/lessons/archive/` with the reason, and it is never shown again. The same command ends any remind lesson the person says no longer applies. A gate or block lesson only the person can end, change or replace: when `nsit` refuses, put the command in your reply, even if they asked for a short one. `nsit skip` is not the answer.

A **gate** or **block** lesson is not yours to end, update or supersede: `nsit end`, `nsit add --update` and `nsit add --supersedes` refuse it when you run them, and change nothing. When its end condition has come true, or you think it no longer fits, tell the person why. They lift it from their own terminal (`nsit end <id> --because "…"`) or by editing or deleting the lesson file. The refusal is kept, and the next session start reminds the person too, but that is no reason to leave the command out of your reply.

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

- `"from_failure"` is the id from the note. The plugin copies the failing command, its error line and the command that worked into the lesson as its evidence, so don't copy them yourself. If you were given no id, leave `from_failure` out: when exactly one failed command of this session matches `scope.commands`, the plugin takes it.
- A lesson with `"by": "failure"` needs `from_failure` and a `scope.commands` regex that matches the failing command. The note suggests one.
- When the person corrected the command, record their words as usual (`"by": "user"`) and add `"from_failure"` too, so the failure stays as evidence.
- Later, a failure of a covered command shows the lesson next to its error. In gate mode the first run of the command is refused with the lesson, and running it again is allowed.

## When the plugin flags the person's message

- A message that looks like a lesson comes with a note from the plugin. If it states something durable, record it with `nsit add` in the same turn. If it was only a request for the task at hand ("don't touch the tests for now"), run `nsit skip --reason "one-off request for this task"`. It prints nothing. Then carry on, and never mention the note, the skip or the plugin in your reply to the person.
- If you end your reply without recording or skipping, the plugin sends you back once. Do one of the two, and still say nothing about it.
- A **draft** is a flagged remark that was never recorded. Drafts are listed at session start. For each: if it is durable, record it with `nsit add` and put `"from_draft": "D-0001"` in the JSON (the draft is then removed). If it is not, run `nsit discard D-0001`. Do this quietly, alongside the person's task.
