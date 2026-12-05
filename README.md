# nsit: Never Say It Twice

A Claude Code plugin that keeps what a person tells Claude once (decisions, corrections, failures) and brings it back where and when it applies. See `GLOSSARY.md` for the words it uses and `docs/adr/` for why it works the way it does.

_Install instructions and the full list of what it writes are still to come (issue #14). This section is the part that has to be there from the start: the model call._

## The model call

Most lessons are caught by phrase patterns in the `UserPromptSubmit` hook ("from now on", "until the redesign is merged", "I told you"). Patterns alone miss lessons said in passing, so the plugin also asks a small model, in the background, whether each message holds a lesson (ADR 0004).

- **What is sent.** The person's message, after secret redaction (keys, tokens, passwords and the like become `[REDACTED:...]`) and cut to 4000 characters, inside a short fixed instruction: answer `LESSON` or `NONE`. Nothing else: no files, no lesson text, no conversation history, no tool output. A message that still looks like a secret after redaction is not sent at all, and neither is a blank one.
- **Where it goes.** The plugin runs `claude -p --model haiku --tools "" --setting-sources ""` on the person's machine, as a detached background process: Claude Code's own headless mode, with Haiku, through the person's existing Claude Code login. It has no tools, loads no settings, plugins, hooks or project files, and runs from the system temp folder, not the project. The plugin has no server and no API key of its own.
- **Why.** On wording the patterns were not tuned on they caught 56–78% of the lessons; Haiku caught all of them, at about $0.0002 per message.
- **What it never does.** It never delays a message: `UserPromptSubmit` starts the judge and returns at once, and its output is not attached to the hook. It never changes anything by itself: the verdict is one word kept in `.claude/nsit/.state/judge-<prompt_id>.json` (gitignored, cleared at session start). At `Stop`, a `LESSON` verdict (or a high-precision pattern) makes the plugin ask Claude once to record the lesson or to run `nsit skip`. If the judge is slow, fails or is offline there is no verdict, and the plugin goes on the high-precision patterns alone. A judge that has not answered in 60 seconds is killed. `Stop` does not wait for the judge, so a reply that ends before it answers (a one-line answer, say) is not sent back; the late verdict still turns the remark into a draft at the next message or session start.
- **Turning it off or replacing it.** `NSIT_JUDGE=off` in the environment makes no model call at all (lessons are then caught by the patterns alone). `NSIT_JUDGE='<shell command>'` replaces the judge: the command gets the judge prompt on stdin and prints `LESSON` or `NONE`. `NSIT_JUDGE_TIMEOUT=<seconds>` changes the 60 seconds.
