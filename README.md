# nsit: Never Say It Twice

A Claude Code plugin that keeps what a person tells Claude once (decisions, corrections, failures) and brings it back where and when it applies. See `GLOSSARY.md` for the words it uses and `docs/adr/` for why it works the way it does.

## What it does

You tell Claude something once ("money is always integer cents", "never use `--no-verify`", "until the redesign is merged, leave `src/legacy/` alone") and the plugin keeps it as a **lesson**, then puts it in front of Claude again where and when it applies, in later sessions too.

- **Catches** decisions and corrections in your messages (phrase patterns plus the background model check below), and commands that failed and then worked. Claude records each one with the `nsit` command; a lesson that was not recorded is kept as a draft.
- **Shows** a lesson only where it applies: always-on lessons at session start and to every subagent when it starts (within 8 lines), the rest when Claude first touches a path, command or task in its scope.
- **Enforces** it in three strengths: *remind* (shown), *gate* (the first in-scope edit is refused once, with the lesson as the reason) and *block* (an action that breaks a checkable rule is refused every time). A lesson broken a second time moves up a level.
- **Keeps itself tidy**: refuses a lesson that contradicts or repeats another, ends a lesson when its end condition is met (branch merged, date, path appears or goes away), notices lessons and `CLAUDE.md` lines that name paths that no longer exist, and fixes a contradicting or moved `CLAUDE.md` line in place (never appending, and only with your approval of the edit).
- **Never keeps a secret**: free text is redacted before it is written anywhere, and a lesson that still holds a secret is refused.

## Install

Needs Claude Code and `python3` on the PATH (without `python3` the hooks do nothing and exit quietly). `git` is needed too for the branch-merged end condition and for following renamed paths; without it the rest still works.

```
/plugin marketplace add thebrankoo/nsit
/plugin install never-say-it-twice@never-say-it-twice
```

Or from a shell: `claude plugin marketplace add thebrankoo/nsit --scope project` then `claude plugin install never-say-it-twice@never-say-it-twice --scope project`. To try a local clone instead, use its path in place of `thebrankoo/nsit`, or run `claude --plugin-dir /full/path/to/nsit/solution`.

Then work as usual. There is nothing to configure: the hooks (`SessionStart`, `SessionEnd`, `SubagentStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PreCompact`, `Stop`) all go through one dispatcher, and two skills (`record-lesson`, `fix-instructions`) tell Claude how to record a lesson and how to repair instructions. Ask Claude to run `nsit list` to see what is kept; `nsit help` lists the other commands (`add`, `skip`, `discard`, `end`, `fix-instructions`).

## What it writes, and where

Everything is in the project, under `.claude/nsit/`. Nothing is written to your home folder, and the plugin has no server; the only thing that leaves your machine is the background model check described below.

nsit never reads or writes through a symlink there. If `.claude`, `.claude/nsit` or anything inside it is a symlink (a cloned repository can commit one), nsit is off for the session: it touches nothing, and session start tells Claude which link to remove. `tests/test_store_symlinks.py` checks this for every hook and command: your home folder, a folder next to the project and a project folder the link points at stay byte-for-byte unchanged.

| Path | What | In git? |
| --- | --- | --- |
| `.claude/nsit/lessons/L-0001-<words>.md` | One file per active lesson: frontmatter (rule, why, source, scope, mode, end condition) and a readable body | committed, yours to review |
| `.claude/nsit/lessons/archive/` | Lessons that ended or were replaced, with the reason; never shown to Claude again | committed |
| `.claude/nsit/log.jsonl` | Append-only history of every change to the lessons, and of each change skipped because a lesson file could not be written (`write-skipped`) | committed |
| `.claude/nsit/drafts/D-0001.md` | Remarks flagged as lessons but never recorded | gitignored |
| `.claude/nsit/failures.json` | The latest failed commands, kept across sessions | gitignored |
| `.claude/nsit/remarks.json` | Skipped remarks: your words (redacted) from the last 20 messages Claude decided were one-offs, so saying one again is noticed (ADR 0010) | gitignored |
| `.claude/nsit/failures.lock` | Empty lock file, so two hooks running at once don't both rewrite `failures.json` and lose a failure | gitignored |
| `.claude/nsit/remarks.lock` | Empty lock file, so two hooks running at once don't both rewrite `remarks.json` and lose a remark | gitignored |
| `.claude/nsit/.state/` | Session scratch, one folder per session (`.state/<session_id>/`: the current turn, what was already shown, judge verdicts, and `crons.json`, SHA-256 hashes of the session's scheduled prompts), so two sessions open in one project keep their own. A session start clears its own folder (compaction keeps the turn, verdicts and hashes), a session end deletes it, and a folder untouched for a day is swept at the next session start, its pending remark kept as a draft. Shared by all sessions: the skip record `skipped.jsonl` (the newest 200 lines) | gitignored |
| `.claude/nsit/.gitignore` | Created by the plugin to keep the gitignored items above out of git | committed |
| `.claude/nsit/.gitattributes` | Created by the plugin with `log.jsonl merge=union`, so merging two branches that both recorded lessons keeps both sides' log lines instead of conflicting; other lines you add are kept | committed |

### Editing a lesson by hand

A lesson file is yours to edit. The frontmatter is one `key: value` per line; a value is JSON (`mode: "gate"`, `scope: {"paths": ["src/billing/**"]}`) or, for a word, plain (`mode: gate`, `status: active`). `mode` and `status` are not case-sensitive. The plugin rewrites the body from the frontmatter, so edit the frontmatter, not the body.

Path scopes are globs: `*` and `?` stay in one folder, `**` crosses folders, `{a,b}` and `[abc]` work. A `[...]` group of two or more characters also matches its own text, so `app/[id]/**` covers a Next.js or SvelteKit route folder named `[id]`; a one-character or negated group (`[a]`, `[!a]`) is only a class.

If a line cannot be read (a trailing comma in a list, a missing quote, a `mode` that is not `remind`, `gate` or `block`, a value written over several lines, or a deleted `status`, `mode`, `rule`, `scope` or `id` line; the other lines can be deleted without harm), the lesson is **not applied** at all, rather than applied on a guess: it would otherwise lose its scope and apply everywhere. Session start tells you and Claude which lesson and which line, `nsit list` shows it under "Unreadable", and the plugin never rewrites that file, so your edit stays as you wrote it. Fix the line and the lesson applies again by itself. `nsit end` refuses to end it until then.

Every lesson id is unique, across active and archived lessons. Two branches that each recorded `L-0002`, merged, or a lesson file you copied, would give two lessons one id. The next session start (and `nsit end`, `nsit add --supersedes` or `--update`, before they look an id up) renumbers the later one by its `source.time` (ties: the file name) to the next free id. Its file is renamed with the same words, a `supersedes` or `superseded_by` link that both sides agree on follows it, and a `renumber` line goes into `log.jsonl`. Session start says which lesson moved: commit the renamed file. Every clone makes the same rename, so a teammate's identical commit merges cleanly. `nsit list` shows duplicates under "Duplicate ids" and changes nothing.

### Only you lift a gate or block lesson

Claude can end, rewrite or replace a **remind** lesson. A **gate** or **block** lesson is yours: when Claude runs `nsit end`, `nsit add --update` or `nsit add --supersedes` on one, the command refuses and changes nothing, and Claude tells you why it thinks the lesson should go. You lift it from your own terminal, `nsit end L-0001 --because "…"`, or by editing or deleting its file. Editing the lesson file directly is left to Claude Code's own permissions and to your review of the diff (ADR 0012).

The plugin edits `CLAUDE.md` or `.claude/rules/` only to fix an existing line in place, through Claude's own Edit tool, so you approve each edit. It never adds a lesson to them. Secrets (keys, tokens, passwords) are redacted before anything is written, and nothing is copied from conversation transcripts.

## Size limits

Everything the plugin keeps, and everything it puts in front of Claude, has a size limit, so one pasted paragraph or one very broad lesson cannot fill the context.

- **`nsit add` refuses, and writes nothing,** a lesson with a `rule` over 300 characters, a `why` over 600, an `until` (its text, branch or path) over 200, a `source.by` over 40, a `target` over 80, more than 20 `scope.paths`, 10 `scope.commands` or 20 `anchors`, or any one of those entries over 200 characters. The refusal names each field, its length and the limit, so Claude can say it shorter. Nothing is cut silently.
- **Your words are clipped, not refused.** The part of your message kept as `source.words` is cut at 600 characters, as drafts and remarks are.
- **What Claude is shown is one short line per lesson** (160 characters) and at most 5 lessons at a time. When an action breaks more than 5 lessons, or you say again what more than 5 lessons hold, the note lists 5 (the ones that just moved up a mode first) and says how many more. `nsit list` shows a rule cut at 80 characters and where it applies cut at 60; the lesson file keeps all of it. Its last section, "Ended", lists the 10 most recently ended or superseded lessons with the reason (cut at 60), each on one line, then how many more are in `.claude/nsit/lessons/archive/`.
- **Lessons already on disk** with longer text are still read and applied, and shown cut the same way. The limits apply only when `nsit add` writes.

## Only what you type teaches

Claude Code also starts turns on its own: a background agent reporting back, another session's message, a message after a usage limit, a scheduled task or `/loop` run. A message like that is never saved as a turn, never becomes a lesson or a draft, never gets a nudge or a send-back, never goes to the model check, and never counts as a repeated correction. It still gets the task-scoped lessons that match its text. The pending message you typed is left alone while it arrives.

How the plugin tells (ADR 0009): the `source` field of the hook payload, once Claude Code sends it; else a known wrapper at the start of the text (`<task-notification>`, `Another Claude session sent a message:`, ...); else the text of a scheduled prompt listed by this session's last `Stop`. Of those prompts only SHA-256 hashes are kept, in `.claude/nsit/.state/<session_id>/crons.json`. Each message skipped adds one line to `.claude/nsit/.state/skipped.jsonl`: time, session, prompt id, kind and signal, never its text. If nothing says a message was not typed, it counts as typed. A bare `/loop` and scheduled tasks the plugin cannot see therefore still teach.

## The model call

Most lessons are caught by phrase patterns in the `UserPromptSubmit` hook, on messages you typed ("from now on", "until the redesign is merged", "I told you"). Patterns alone miss lessons said in passing, so the plugin also asks a small model, in the background, whether each message holds a lesson (ADR 0004).

- **What is sent.** The person's message, after secret redaction (keys, tokens, passwords and the like become `[REDACTED:...]`) and cut to 4000 characters, inside a short fixed instruction: answer `LESSON` or `NONE`. With it go your skipped remarks, if there are any: the words of up to 20 earlier messages Claude decided were one-offs, redacted when they were kept and cut to 300 characters each, so the judge can answer `RETURNING <n>` when the new message says one of them again (ADR 0010). Nothing else: no files, no lesson text, no conversation history, no tool output. A message that still looks like a secret after redaction is not sent at all, and neither is a blank one.
- **Where it goes.** The plugin runs `claude -p --model haiku --tools "" --setting-sources ""` on the person's machine, as a detached background process: Claude Code's own headless mode, with Haiku, through the person's existing Claude Code login. It has no tools, loads no settings, plugins, hooks or project files, and runs from the system temp folder, not the project. The plugin has no server and no API key of its own.
- **Why.** On wording the patterns were not tuned on they caught 56–78% of the lessons; Haiku caught all of them, at about $0.0002 per message (a few times that once skipped remarks ride along, still well under a cent).
- **What it never does.** It never delays a message: `UserPromptSubmit` starts the judge and returns at once, and its output is not attached to the hook. It never changes anything by itself: the verdict is one word kept in `.claude/nsit/.state/<session_id>/judge-<prompt_id>.json` (gitignored, cleared at session start). At `Stop`, a `LESSON` verdict (or a high-precision pattern) makes the plugin ask Claude once to record the lesson or to run `nsit skip`. A `RETURNING` verdict does so even if Claude already skipped this turn, quoting what you said the first time: the second telling is enough. Claude may still skip once it knows; that skip is final. If the judge is slow, fails or is offline there is no verdict, and the plugin goes on the high-precision patterns alone. A judge that has not answered in 60 seconds is killed. `Stop` does not wait for the judge, so a reply that ends before it answers (a one-line answer, say) is not sent back; the late verdict still turns the remark into a draft at the session's next message or its end.
- **Turning it off or replacing it.** `NSIT_JUDGE=off` in the environment makes no model call at all (lessons are then caught by the patterns alone). `NSIT_JUDGE='<shell command>'` replaces the judge: the command gets the judge prompt on stdin and prints `LESSON`, `NONE` or `RETURNING <n>`. `NSIT_JUDGE_TIMEOUT=<seconds>` changes the 60 seconds.
