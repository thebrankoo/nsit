# Back the phrase patterns with a background model check

Phrase patterns alone don't find enough lessons. On messages they were not tuned on, they caught 56–78% of the lessons, against a target of 90%. Every widening also raised the false alarms, to 12–15% of ordinary requests. A Haiku judge caught every lesson on the same sets, with no false alarms, at about 0.8 s and $0.0002 per message. Evidence: `prototypes/hook-probes/FINDINGS.md` on branch `prototype/hook-probes` (commit 6ed5acd).

How it works:

- **On the user's message:**
  - The `UserPromptSubmit` hook still runs the patterns. A match nudges Claude to record the lesson in the same turn.
  - The same hook starts a **detached** Haiku judge (`claude -p --model haiku`) on the user's message. The judge writes its verdict to `.claude/nsit/.state/`, keyed by `prompt_id`.
- **At `Stop`:**
  - The hook reads the verdict for the turn's `prompt_id`.
  - It sends Claude back once if the judge said lesson, or a high-precision pattern matched (e.g. "until …", "from now on", "I told you"), and Claude neither recorded a lesson nor ran `nsit skip`.
  - The reason it gives asks Claude to record the lesson, or to run `nsit skip` and finish without mentioning it.
- **No verdict yet** (the judge was slow or failed): fall back to the high-precision patterns only. Unconfirmed remarks are saved as drafts.

The patterns and the judge run only on typed messages, not on messages Claude Code starts on its own (#16, [ADR 0009](0009-only-typed-messages-teach.md)).

This extends ADR 0001, which kept "a cheap model check at `Stop`" open as an add-on. The check still decides at `Stop`, but it starts on the user's message. The README must explain the model call: what is sent (the user's message, after secret redaction), where it goes and why.

## Considered Options

- **Patterns only**: rejected. Recall falls short on phrasing said in passing. A false alarm also costs a visible turn: in the prototype, Claude's final message became "I didn't record a lesson because …".
- **A built-in `prompt`-type hook at `Stop`**: rejected. The `Stop` payload doesn't carry the user's message, only `prompt_id`, `last_assistant_message` and `transcript_path`.
- **Calling the judge inline in `UserPromptSubmit`**: rejected. Starting `claude -p` takes about 5.5 s of wall-clock time on every message.
- **The judge alone, without patterns**: rejected. It missed "leave that page alone until the redesign is merged", the challenge brief's own example, and patterns give the in-turn nudge for free.
