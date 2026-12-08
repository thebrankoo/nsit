# Learn from failed commands: capture on failure, propose on three triggers, keep the evidence

Failures are captured from `PostToolUseFailure` on Bash only. A Bash call refused by permissions fires no post hook (hook prototype), so a PreToolUse without a matching post cannot stand for a failure. An interrupted call, and the plugin's own `nsit` commands, are not failures.

Each failure is kept as a numbered record (`F-0001`) in `.claude/nsit/failures.json`, gitignored: the command's main part and its first error line, redacted like everything else (ADR 0005), the latest 50 only. The main part is the last part of the command that is not a `cd`, without `FOO=1` or `sudo` in front, worked out from the raw command before its whitespace is collapsed. A compound or heredoc command (files written with `cat <<'EOF'`, then `npm test`) would otherwise hide the part that ran behind the files it wrote, or lose it at the length limit; the hook only gets the combined error output, so the main part is the rule. The splitter knows heredocs: their lines are not command parts, so a lesson's command regex never matches text inside one. The command that worked is kept the same way. The records survive session starts, which is how "the same failure in a later session" is noticed.

A failure is proposed as a lesson only when: a similar command succeeds after it in the same session; the same command fails with the same error line in a later session (a fix is not needed); or the person corrects something after a failure. "Similar" means a different command that shares a word with the failed one (`test` in `npm test` and `vitest` in `pnpm vitest run`). A failure already covered by a lesson is never proposed again. Anything else is noise the ledger should not carry.

The proposal is a note to Claude in the same turn (`additionalContext`), not a send-back: a failure is not something the person said, so there is no flagged message to settle and nothing to send Claude back for.

A lesson learned from a failure is `source.by: "failure"`, must name its failure (`from_failure`) and be scoped to commands. The plugin, not Claude, copies the failing command, error line and the command that worked into the lesson's `evidence`, so the evidence is the redacted original. Such a lesson is not always-on: it comes up next to the error of a failing command it covers, and in gate mode before the first such command (a refusal, like ADR 0003). Only gate and block lessons come up before a command: text a hook adds before a command reaches Claude after it has run (ADR 0003), so a reminder is shown next to the error instead. The lesson's `scope.commands` must match the failing command (otherwise it would never show), and a command is matched whole or by any of its parts outside quotes, `cd app && FOO=1 npm test` is covered by `^npm test`.

## Considered Options

- **Let Claude copy the evidence into the lesson**: rejected because it can paraphrase or leak what was redacted.
- **Propose at every failure**: rejected because most failures are typos and flaky runs.
- **Send Claude back at Stop until it records**: rejected because only a person's message can be a missed lesson.
