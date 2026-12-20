# Inject lessons just in time, and refuse the first in-scope edit for gated lessons

Lessons are shown as one-line reminders at the moment their scope matches: in the user's message, after Claude reads or searches an in-scope path, or before a risky command. Session start shows only the standing instruction, the always-on lessons and a count. Lessons in gate or block mode, and the first Write of a new file in a scope with reminders not yet shown, are delivered by refusing the edit with the lessons as the reason. This is deliberate. Text a hook adds before an edit reaches Claude only after the edit has run, and a refusal is the one way certain to arrive before it.

## Considered Options

- **Everything at session start**: rejected because rules would appear outside where they belong, and the context cost grows with every lesson.
- **An index plus `nsit recall` on request**: rejected because it relies on Claude choosing to look lessons up.
- **Generated path-scoped `.claude/rules/` files**: rejected because they make a second copy of each lesson and can't scope by task or command.

_Update (ADR 0007, #8): a block-mode lesson refuses an action that breaks it every time, not once. A block lesson an action does not break is still shown once, like a gate lesson._

_Update (ADR 0006, #66): a command lesson in remind mode comes up right after the first command of the session it covers, not before it: text added before a command reaches Claude only after it has run anyway. Only gate and block lessons come up before a command, as a refusal._

_Update (ADR 0013, #78): a task lesson also comes up, and gates, on its learned paths: the files edited in a turn where its keywords matched._
