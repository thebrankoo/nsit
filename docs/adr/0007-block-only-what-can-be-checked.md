# Count violations and block only what the plugin can check

A lesson carries `violations`, an integer. It goes up when an action goes against the lesson and when the person says it again. At 2 a lesson that is not already in block moves up: to block if the plugin can check an action against it, otherwise to gate. Each violation and each escalation is a line in `log.jsonl`, so the reason a lesson escalated can be read back.

**Checkable** means the lesson names a command regex and forbids that command (see below), a `target` with a `polarity`, or paths with a rule to leave them alone ("do not change", "leave it alone", "frozen", "read-only", read from the rule only). Only a checkable lesson is ever blocked; a rule the plugin can't judge is shown (gate) but never refused on a guess. A rule stated with "never" or "must not" starts in block when it is checkable, in gate when it is not.

**What breaks a lesson**, judged on the action only (never on Claude's intent):

- a Bash command matching the lesson's command regex, when the lesson forbids the command: its rule or the person's words say so ("not", "never", "-n't", "avoid", "instead of", "rather than", "stop", "no longer"), or it was learned from a failure. Without such wording the regex only says where the lesson applies: "after an issue branch is merged, push main", scoped to `^git merge --no-ff`, is shown at the merge and never broken or blocked by it (at first every matching command broke a lesson, so such a lesson counted each merge as a violation, moved up to block and refused the merge it follows). A lesson with a target also needs the target rule broken in the command; a lesson learned from a failure (it has `evidence.command`) is broken only by repeating the failed command: one of the command's parts (without its `FOO=1 sudo` in front, `cd` parts skipped) equals it, so `npm test -- --run src/a.test.ts` is no repeat of a failed `npm test`, whether or not the fix (`evidence.worked`) is known;
- a file change under the lesson's path scope when the lesson has a target and the change breaks it, or when it has no target and the rule says to leave the files alone ("do not change", "leave it alone", "frozen", "read-only"). A rule like "never use floats in `src/billing/`" is not checkable by path alone, so it starts in gate: only a target can be broken there. Without that, every edit in the folder would be a violation;
- a lesson with no path or command scope but a target: any file change or command that breaks the target;
- `forbid`: the new text (an edit's `new_string`, a Write's `content`, a command) contains the target. `require`: a command must contain it. A require is judged on commands only: an edit shows a fragment, and a whole file is no place to demand a phrase.

Lessons with only a task or always-on scope and no target are never broken by an action. They can still be broken by the person repeating themselves.

**Repeated corrections.** A message counts against a lesson when it shares enough words with what the person said the first time: two, when the message is a complaint or a "told you" (the `repeat`, `you-keep`, `correction-*` and `not-how` phrase patterns); three and 80% of the lesson's own words otherwise. This is plain word overlap, run on the message before Claude sees it, so it costs nothing and misses a repeat that is worded very differently (the background model check, ADR 0004, is the place to improve that). The message that first states a lesson cannot count against it: the lesson does not exist yet.

**Where it runs.** `PostToolUse` after Edit, Write, MultiEdit, NotebookEdit and Bash counts violations of lessons not already in block; `UserPromptSubmit` counts repeats; `PreToolUse` refuses, every time and without recording the lesson as shown, an action that breaks a block lesson, before the gate looks at it. The count is read and written under a lock, because hooks of parallel tool calls run at the same time.

**Target and polarity are shared with conflict detection** (#11), where `target` is a phrase naming what the rule is about ("package manager") and `polarity` says forbid or require. One field serves both: for enforcement the target is matched as a literal text, so a phrase that never appears in an action never forbids anything, and a `require` is only judged on commands, so a phrase target can't make every file write a violation. Naming a literal target ("--no-verify") is what makes a rule checkable.

## Considered Options

- **Block on scope alone (any edit under a path)**: rejected. A convention scoped to a folder would block all work there after two edits.
- **Match the target as a regex**: rejected. A literal text cannot be invalid or slow, and the same field serves paths and commands.
- **Count violations per session**: rejected. The point is a rule that keeps being broken across sessions; the count lives on the lesson.
