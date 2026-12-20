# Never Say It Twice

A Claude Code plugin that keeps what a person tells Claude once (decisions, corrections, failures) and brings it back where and when it applies, so they never have to say it twice.

## Kept knowledge

**Store**:
The `.claude/nsit/` folder and everything in it: lessons, the archive, drafts, `log.jsonl`, the gitignored `lifts.json` (pending lifts), the gitignored `learned.json` (learned paths) and the gitignored `.state/`. See ADR 0011 for symlinks in it.
_Avoid_: memory, cache

**Lesson**:
One kept record of something learned in a session, carrying its rule, why, source, scope and end condition.
_Avoid_: memory, note, entry

**Rule**:
The single-sentence directive inside a lesson.
_Avoid_: lesson (for the sentence itself), policy

**Instruction**:
A line in `CLAUDE.md` or `.claude/rules/` that the plugin did not write as a lesson.
_Avoid_: rule, lesson

**Instruction fix**:
The in-place edit of an instruction line that a lesson contradicts, that names a path that moved, or that repeats another line (`nsit fix-instructions` finds them, Claude edits, the person approves). A lesson is never appended to an instruction file.
_Avoid_: sync, export

**Typed message**:
A message the person typed in this session. Only a typed message can become a lesson, a draft or a repeated correction; a message Claude Code starts on its own (a background agent reporting back, another session's message, a scheduled run) never does.
_Avoid_: user message, prompt (Claude Code calls all of these prompts)

**Draft**:
A remark flagged as a likely lesson (by a phrase pattern or the judge) that was never completed into one.
_Avoid_: pending lesson, candidate

**Nudge**:
The note Claude gets in the same turn when a message looks like a lesson, asking it to record the lesson or to skip. A failed command that may be worth a lesson gets a note too, asking only to record it (there is nothing to skip: ignoring it is enough).
_Avoid_: reminder (that is a mode)

**Judge**:
The small model (Haiku, through `claude -p`) that reads each redacted message in the background and answers whether it holds a lesson. It never delays a message and never records anything.
_Avoid_: classifier, reviewer

**Verdict**:
The judge's one-word answer for one message, `LESSON` or `NONE`, kept by prompt_id in the gitignored state. No verdict (slow, failed, off) means the high-precision patterns decide alone.
_Avoid_: result, score

**Send-back**:
The one time per turn the plugin stops Claude from finishing because a message got neither a lesson nor a skip, and the judge said it holds a lesson or a high-precision pattern matched. A message only a weak pattern flagged is not sent back.
_Avoid_: retry, loop

**Skip**:
Claude's silent statement that a flagged message was not a lesson (`nsit skip`). It ends the send-back and saves no draft; the message is kept as a skipped remark.

**Skipped remark**:
A typed message Claude skipped, kept on this machine only (never committed), so that saying it again can be noticed. The last 20 are kept.
_Avoid_: draft (that was never completed, not declined), one-off

**Returning remark**:
A typed message that says again what a skipped remark said, in any words. The second telling is enough: Claude is told it was skipped before and asked to record it as a lesson, and may still skip it once it knows.
_Avoid_: repeated correction (that repeats an active lesson)

**Source**:
Who said a lesson, when, in which session, and their words.
_Avoid_: origin, provenance

**Failure**:
A Bash command that failed, kept with its error line (`F-0001`), unless every part of it only looks at things (`ls`, `grep`, `cat`...). It becomes a lesson only when Claude records one from it, naming it (`from_failure`) or, when exactly one failure of the session matches the lesson's scope, leaving the id out.
_Avoid_: error log

**Evidence**:
The failing command, its error line (the line that reads like an error, else its exit code) and the command that worked, kept inside a lesson learned from a failure.
_Avoid_: proof, context

## Where and when

**Scope**:
Where a lesson applies: the paths, commands or tasks it is meant for. A tasks scope also reaches the files learned for it (its learned paths).
_Avoid_: context, area

**Learned path**:
A file Claude edited in a turn where a task lesson's keywords matched the person's message, kept against that lesson in the gitignored `learned.json`. From then on a Read, Grep or Glob of it brings the lesson up, and the first edit of it is gated for gate and block lessons. It never blocks and never counts a violation (ADR 0013).
_Avoid_: inferred scope, guessed path

**Always-on lesson**:
A lesson with no path, task or command scope, shown at the start of every session and to every subagent when it starts. A lesson scoped to commands is not, whether the person said it or it was learned from a failure: it comes up after the first matching command of the session, and next to the error each time that command fails.
_Avoid_: global rule

**End condition**:
The condition under which a lesson stops applying: a branch merged, a date, a path that appears or goes away (checked by the plugin), or a text only Claude can judge (`nsit end`).
_Avoid_: expiry, TTL

**Main line**:
The branch a project's finished work lands on: local `main` or `master`, else what `origin/HEAD` points to (the first that exists). A `branch_merged` end condition holds when the branch is merged into the checked-out branch or into the main line, so a merge made in another worktree or while another branch is checked out counts.
_Avoid_: trunk, default branch

**Stale**:
Said of a lesson or instruction whose anchors (paths it names) no longer exist, with no rename in git's history to follow. A stale lesson is not applied; it comes back by itself when its paths do.
_Avoid_: outdated, expired

**Unreadable**:
Said of a lesson file with a line the plugin cannot read (a malformed value, a `mode` or `status` it does not know, a block-style YAML value, a word where an object belongs), or with a line missing that the plugin always writes and that changes what the lesson does (`status`, `mode`, `rule`, `scope`, and `id` for a file named like a lesson). Like a stale lesson it is not applied and comes back by itself, once the line is fixed, but it is worked out on every read and never written into the file: the plugin does not rewrite a file it could not read. Session start and `nsit list` name it and the key.
_Avoid_: broken, invalid, corrupt

**Repair**:
Rewriting a lesson's anchors, scope and the paths in its rule and why to where git shows they moved (a rename, committed or not). Logged. A `CLAUDE.md` or `.claude/rules/` line that names a moved path is reported with its new location, not repaired. A Bash command that runs a moved script is refused with the new path, not rewritten.
_Avoid_: migrate, fix-up

**Renumber**:
Giving a lesson the next free id because another lesson, active or archived, has the same one (a merge, a copied file). The lesson with the earlier `source.time` keeps the id, with ties broken by file name, so every clone renumbers the same way. Logged, and named at session start.
_Avoid_: re-id, reassign

**Superseded**:
Said of a lesson replaced by a newer lesson that contradicts it. The old lesson moves to the archive and the new one names it.

**Possible conflict**:
An active lesson that a new lesson may contradict or repeat: it has the same target in an overlapping scope, rival tools in an overlapping scope (one names npm, the other yarn: another tool of the same group), words in common, or the very same scope. `nsit add` refuses until Claude chooses to supersede it, update it or keep both as distinct. Opposite polarity on the same target is a certain conflict, which cannot be kept as distinct.
_Avoid_: clash, collision

**Ended**:
Said of a lesson whose end condition was met, or that someone ended with `nsit end`: Claude ends only a remind lesson, the person any lesson (ADR 0012). It moves to the archive with the reason it ended.

**Lift**:
To end, update or supersede a gate or block lesson, or edit or delete its file. Only the person lifts one: Claude's `nsit end`, `nsit add --update` and `nsit add --supersedes` refuse it (ADR 0012). Claude ends, updates and supersedes remind lessons freely.

**Pending lift**:
A refused lift that the plugin keeps in `.claude/nsit/lifts.json` (gitignored), so the person hears of it. Every session start names it to Claude and to the person, with the `nsit end` command the person runs, until the person ends or changes the lesson, or the lesson stops being a gate or block lesson with the same rule (ADR 0012).
_Avoid_: request, appeal

**Archive**:
Where ended and superseded lessons are kept (`.claude/nsit/lessons/archive/`): still readable as history, never shown to Claude again.

## Enforcement

**Mode**:
How strongly a lesson is enforced: remind, gate or block.

**Gate**:
The refusal of the first edit in a scope whose lessons this agent has not been shown, with those lessons as the reason; the retry is allowed. Also applies to the first Write of a new file there, and to the first Bash command that a gate-mode lesson's command scope covers.
_Avoid_: block (that is a mode that refuses every time)

**Block**:
The refusal, every time, of an action that breaks a block-mode lesson. A lesson starts in block when the person's own words say "never" or "must not" and the plugin can check it, when it is a checkable leave-alone rule (a path scope and a rule to leave those files alone, e.g. "Do not change files in src/legacy/"), or reaches it by escalation. Only an action the plugin can check is blocked: a command matching the lesson's command regex, an edit under its path scope when the rule is to leave them alone, or a change or command that breaks its target.
_Avoid_: gate (that refuses once)

**Violation**:
An action or repeated correction that goes against an active lesson. The number is kept on the lesson (`violations`) and each one is logged.
_Avoid_: breach, miss

**Checkable**:
Said of a lesson the plugin can judge an action against: it names a command regex and forbids that command ("use pnpm, not npm"; "after a merge, push" only applies at the merge), or has a target with a polarity, or names paths and says to leave them alone. Only a checkable lesson is ever blocked; any other caps at gate.

**Repeated correction**:
A typed message that says again what an active lesson already holds. It counts as a violation of that lesson.
_Avoid_: repeat (for the lesson itself)

**Escalation**:
A lesson broken a second time moving up to block, or to gate when the plugin can't check it. Logged.
_Avoid_: promotion

**Target**:
The one thing a rule is about, with a polarity (forbid or require). Two lessons with the same target and opposite polarity conflict for certain. Named as a literal text ("--no-verify"), it also makes a rule checkable that has no path or command to check.
