# Task lessons learn the files they were edited on

A task lesson comes up only when the person's message matches its keywords. For a lesson with the task `flag` and the rule "document every new flag", the message "add a --verbose option" shares no keyword with it. So the rule never came up, and the flag was added undocumented (GH-78 feedback).

The decision:

- **Edits are learned.** When a message matches a task lesson's keywords, every file Claude edits in that turn is kept as a **learned path** of that lesson. The paths are kept in `.claude/nsit/learned.json`, keyed by lesson id, and that file is gitignored, so the paths stay on this machine. The lesson file is never changed.
- **A learned path brings the lesson up.** From then on, a Read, Grep or Glob of a learned path shows the lesson, with no keyword in the message. A Grep or Glob of a folder counts when a learned path lies directly in it.
- **A learned path gates.** The first edit of a learned path is refused once for a gate or block lesson, as for a path scope. A Write of a new file is gated under any mode, since Claude may never have read the lesson.
- **A learned path never blocks.** It never counts a violation and never moves a lesson up a mode. Only showing and gating use it.
- **A reworded lesson starts again.** Each learned path is tied to the rule the lesson had when it was learned. A new rule has none.
- **The store is bounded.** A lesson keeps at most 20 learned paths, newest first, and at most 200 lessons are kept, the ones learned most recently.

## Considered Options

- **The background judge proposes the paths for a new lesson**: rejected. The judge (ADR 0004) answers one word, has no tools and never sees the project's files. Its paths would be a guess, offered only at `nsit add`.
- **Writing learned paths into the lesson's committed `scope.paths`**: rejected. The plugin would rewrite the person's lesson on its own. A path scope also drives stale checks, possible conflicts, leave-alone blocks and repairs, so a learned path would reach all of them.
- **Asking Claude to always give paths with a task**: rejected. It relies on Claude, and the files are often not known when the lesson is said.

## Consequences

Learned paths are per machine. A teammate's clone learns its own. A path learned by chance (an unrelated edit in the same turn) brings the lesson up there too. The cap and the reset on a rule change bound that. Deleting `learned.json` forgets all learned paths.
