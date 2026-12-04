# Never Say It Twice

A Claude Code plugin that keeps what a person tells Claude once (decisions, corrections, failures) and brings it back where and when it applies, so they never have to say it twice.

## Kept knowledge

**Lesson**:
One kept record of something learned in a session, carrying its rule, why, source, scope and end condition.
_Avoid_: memory, note, entry

**Rule**:
The single-sentence directive inside a lesson.
_Avoid_: lesson (for the sentence itself), policy

**Instruction**:
A line in `CLAUDE.md` or `.claude/rules/` that the plugin did not write as a lesson.
_Avoid_: rule, lesson

**Draft**:
A remark flagged as a likely lesson that was never completed into one.
_Avoid_: pending lesson, candidate

**Source**:
Who said a lesson, when, in which session, and their words.
_Avoid_: origin, provenance

## Where and when

**Scope**:
Where a lesson applies: the paths, commands or tasks it is meant for.
_Avoid_: context, area

**Always-on lesson**:
A lesson with no path or task scope, shown at the start of every session.
_Avoid_: global rule

**End condition**:
The condition under which a lesson stops applying.
_Avoid_: expiry, TTL

**Stale**:
Said of a lesson or instruction whose anchors (paths it names) no longer exist.
_Avoid_: outdated, expired

**Superseded**:
Said of a lesson replaced by a newer lesson that contradicts it.

**Archive**:
Where ended and superseded lessons are kept: still readable as history, never shown to Claude again.

## Enforcement

**Mode**:
How strongly a lesson is enforced: remind, gate or block.

**Violation**:
An action or repeated correction that goes against an active lesson.
_Avoid_: breach, miss
