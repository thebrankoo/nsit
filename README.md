# nsit: Never Say It Twice

> A Claude Code plugin. You tell Claude something once. It remembers, and it brings the rule back at the right place and time.

nsit keeps what you tell Claude (decisions, corrections, failed commands) as **lessons**. It shows each lesson again only where it applies, in later sessions too. For the words it uses, see [`GLOSSARY.md`](GLOSSARY.md). For why it works the way it does, see [`docs/adr/`](docs/adr/).

**On this page:** [In short](#in-short) · [Capabilities](#capabilities) · [How it works](#how-it-works) · [Install](#install) · [Commands](#commands) · [What it writes](#what-it-writes-and-where) · [Working with lessons](#working-with-lessons) · [Safety and privacy](#safety-and-privacy) · [Limits](#size-limits) · [Develop](#develop-and-test)

---

## In short

You say it once:

- "Money is always integer cents."
- "Never use `--no-verify`."
- "Until the redesign is merged, leave `src/legacy/` alone."

nsit turns it into a lesson in your project. From then on it does five things:

| Step | What happens |
| --- | --- |
| **Catch** | Finds decisions and corrections in your messages, and commands that failed and then worked. |
| **Keep** | Claude records each one with the `nsit` command. A remark that was never recorded is kept as a draft. |
| **Show** | Shows a lesson only where it applies, so the context stays small. |
| **Enforce** | Reminds, gates or blocks, depending on how strict the lesson is. |
| **Tidy** | Ends lessons that are over, and refuses lessons that conflict or repeat. |

There is nothing to configure. Install it and work as usual.

---

## Capabilities

The full list of what nsit does in version 1.0.1.

**Catch lessons**

- Finds decisions, corrections and temporary rules in what you type, with phrase patterns and a background Haiku check (`NSIT_JUDGE=off` turns the model off).
- Notices when you say something again that Claude had treated as a one-off, and records it the second time. A retraction ("scratch that, ignore what I said") is not a repeat.
- Learns from failures: a command that failed and then worked is kept with its error as evidence. A look-only command that fails is not kept, and a fix is offered only for the same kind of command.
- Keeps an unrecorded remark as a draft, so nothing you said is lost.
- Only what you type teaches: background agents, other sessions, scheduled tasks and `/loop` runs never create lessons.

**Show lessons at the right place**

- Four scopes: always on, paths (globs), commands (regexes) and tasks (keywords).
- Always-on lessons reach every subagent too.
- A command's lessons show the first time it runs, and again next to its errors.
- Each lesson is one short line, at most 5 at a time, so the context stays small.
- Lessons come back after compaction and in later sessions.

**Enforce them**

- Three modes: `remind`, `gate` (refuses the first in-scope edit once) and `block` (refuses every action that breaks a checkable rule).
- A repeated break moves a lesson up one mode.
- "Never" and "must not" rules start strict when the plugin can check them, and leave-alone rules on paths start in `block`.
- Only you lift a `gate` or `block` lesson. Claude cannot end, rewrite or replace one.

**Keep the lessons tidy**

- Refuses a lesson that conflicts with or repeats an active one. Claude then replaces it, rewrites it or keeps both.
- Ends lessons by themselves on a condition: branch merged, a date, a path that appears or goes away. Ended lessons are archived with the reason.
- Reports stale lessons and `CLAUDE.md` lines that name paths that no longer exist, and follows renames through git.
- Refuses a Bash command that runs a script that has moved, before it runs, and names the new path. A script that is gone with no rename is left to the command's own error.
- Fixes `CLAUDE.md` and `.claude/rules/` lines in place when a lesson contradicts them. Nothing is appended, and you approve each edit.
- Gives every lesson a unique id and renumbers duplicates after a merge.
- Merges the history log across branches without conflicts.

**Commands and skills**

- `nsit add`, `skip`, `discard`, `end`, `list`, `fix-instructions` and `help`.
- Skills: `record-lesson` and `fix-instructions`.

**Safety and privacy**

- Redacts secrets before anything is written and refuses a lesson that still holds one.
- Keeps everything in the project under `.claude/nsit/`, as plain files you can review and edit. Lessons and the log are committed, drafts and session state are gitignored.
- Never follows symlinks in its store.
- Caps the size of every field and everything it shows Claude.
- Has no server and no API key. The only thing that leaves your machine is the background model check, through your Claude Code login.
- Needs only `python3`. `git` is optional.

---

## How it works

### 1. Catch

A lesson is caught in three ways:

- **Phrase patterns.** The `UserPromptSubmit` hook looks for wording such as "from now on", "until the redesign is merged" or "I told you".
- **A background model check.** A small model reads each message you typed and says if it holds a lesson. This catches lessons said in passing. See [The model call](#the-model-call).
- **Failures.** A command that failed and then worked is kept, with the error as evidence.

When something looks like a lesson, Claude is asked once to record it (`nsit add`) or to say it was a one-off (`nsit skip`).

### 2. Show

A lesson is shown only where it applies:

| Scope | When Claude sees it |
| --- | --- |
| **Always on** | At session start, and to every subagent when it starts (within 8 lines). |
| **Paths** | The first time Claude touches a matching file (a glob such as `src/billing/**`). |
| **Commands** | Right after the first matching command of the session (a regex), whether it failed or not, and again next to every error of a matching command. |
| **Tasks** | When the task text matches a keyword, and, after that, the first time Claude touches a file it edited while the lesson applied (a learned path). |

### 3. Enforce

Every lesson has a mode:

| Mode | What it does |
| --- | --- |
| `remind` | Shows the lesson. |
| `gate` | Refuses the first in-scope edit once, with the lesson as the reason. |
| `block` | Refuses every action that breaks a checkable rule. |

A lesson that is broken a second time moves up one level. A rule the person states with "never" or "must not" starts in `block` if the plugin can check it (a command scope, a `target` with a `polarity`, or paths with a rule to leave them alone). Otherwise it starts in `gate`. A rule to leave the files in its paths alone ("do not change files in ...") starts in `block` even without "never" (ADR 0007).

### 4. Tidy

- **Conflicts.** A lesson that contradicts or repeats another active lesson is refused. Claude then replaces it (`--supersedes`), rewrites it (`--update`) or keeps both (`--distinct`).
- **End conditions.** A lesson ends by itself when its condition is met: branch merged, a date, a path that appears or goes away. It moves to the archive with the reason.
- **Stale lessons.** Lessons and `CLAUDE.md` lines that name paths that no longer exist are reported. Renames are followed through git. A Bash command that runs a moved script (`scripts/seed_db.sh`, say) is refused before it runs, with the new path (`bin/seed.sh`). The command is not rewritten.
- **Instruction fixes.** A `CLAUDE.md` line that a lesson contradicts, or that names a moved path, is fixed in place. Nothing is ever appended, and you approve each edit.

---

## Install

**Needs:**

- Claude Code.
- `python3` on the `PATH`. Without it, the hooks do nothing and exit quietly.
- `git` is optional. Without it, the branch-merged end condition, following renamed paths and refusing a command that runs a moved script do not work. The rest does.

**From inside Claude Code:**

```
/plugin marketplace add thebrankoo/nsit
/plugin install never-say-it-twice@never-say-it-twice
```

**From a shell:**

```
claude plugin marketplace add thebrankoo/nsit --scope project
claude plugin install never-say-it-twice@never-say-it-twice --scope project
```

**To try a local clone:** use its path in place of `thebrankoo/nsit`, or run `claude --plugin-dir /full/path/to/nsit/solution`.

### What gets installed

- **Hooks.** `SessionStart`, `SessionEnd`, `SubagentStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PreCompact` and `Stop`. All of them go through one dispatcher.
- **Skills.** `record-lesson` tells Claude how to record a lesson. `fix-instructions` tells Claude how to repair instruction files.
- **A command.** `nsit`, which Claude runs for you.

---

## Commands

Claude runs these for you. Ask Claude to run `nsit list` to see what is kept.

| Command | What it does |
| --- | --- |
| `nsit add` | Records a lesson, given as one JSON object on stdin. Refused if it conflicts with or repeats an active lesson. |
| `nsit skip --reason "..."` | Says your last message was not a lesson (a one-off request). |
| `nsit discard <id>` | Drops a draft (`D-0001`) that is not worth keeping. |
| `nsit end <id> --because "..."` | Ends a lesson (`L-0001`) whose end condition has come true. It is archived with the reason. |
| `nsit list` | Shows active lessons, stale and unreadable ones, drafts, and the 10 most recently ended or superseded lessons. |
| `nsit fix-instructions` | Lists the lines of `CLAUDE.md` and `.claude/rules/` that a lesson contradicts, that name a moved path, or that repeat another line. It changes nothing. |
| `nsit help` | Shows the full help, including the JSON fields. |

A lesson is a JSON object with a `rule`, a `why`, a `source` and a `scope`. The `why` is the person's own reason, or `"not stated"` when they gave none; Claude never makes one up. A lesson with `"not stated"` is shown with "no reason given" instead of a reason. The scope is any mix of `{"paths": [...]}`, `{"commands": [...]}` and `{"tasks": [...]}`, or `{"always": true}`. Optional fields include `until` (the end condition), `target` and `polarity`. Run `nsit help` for all of them.

---

## What it writes, and where

Everything is in the project, under `.claude/nsit/`. Nothing is written to your home folder. The plugin has no server. The only thing that leaves your machine is the background model check ([see below](#the-model-call)).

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
| `.claude/nsit/lifts.json` | Pending lifts: gate or block lessons Claude was refused ending or changing, kept so the next session start names them with the command you run (ADR 0012) | gitignored |
| `.claude/nsit/lifts.lock` | Empty lock file, so two hooks running at once don't both rewrite `lifts.json` and lose a pending lift | gitignored |
| `.claude/nsit/learned.json` | Learned paths: the files Claude edited in a turn where a task lesson's keywords matched, so that lesson comes up again on them with no keyword (ADR 0013) | gitignored |
| `.claude/nsit/learned.lock` | Empty lock file, so two hooks running at once don't both rewrite `learned.json` and lose a learned path | gitignored |
| `.claude/nsit/.state/` | Session scratch, one folder per session (`.state/<session_id>/`: the current turn, what was already shown, judge verdicts, and `crons.json`, SHA-256 hashes of the session's scheduled prompts), so two sessions open in one project keep their own. A session start clears its own folder (compaction keeps the turn, verdicts and hashes), a session end deletes it, and a folder untouched for a day is swept at the next session start, its pending remark kept as a draft. Shared by all sessions: the skip record `skipped.jsonl` (the newest 200 lines) | gitignored |
| `.claude/nsit/.gitignore` | Created by the plugin to keep the gitignored items above out of git | committed |
| `.claude/nsit/.gitattributes` | Created by the plugin with `log.jsonl merge=union`, so merging two branches that both recorded lessons keeps both sides' log lines instead of conflicting; other lines you add are kept | committed |

### Symlinks

nsit never reads or writes through a symlink in the store. If `.claude`, `.claude/nsit` or anything inside it is a symlink (a cloned repository can commit one), nsit is **off for the session**. It touches nothing, and session start tells Claude which link to remove. `tests/test_store_symlinks.py` checks this for every hook and command: your home folder, a folder next to the project and a folder the link points at stay byte-for-byte unchanged (ADR 0011).

---

## Working with lessons

### Editing a lesson by hand

A lesson file is yours to edit. Edit the **frontmatter**, not the body: the plugin rewrites the body from the frontmatter.

- The frontmatter is one `key: value` per line.
- A value is JSON (`mode: "gate"`, `scope: {"paths": ["src/billing/**"]}`) or, for a single word, plain (`mode: gate`, `status: active`).
- `mode` and `status` are not case-sensitive.

**Path scopes are globs:**

| Pattern | Meaning |
| --- | --- |
| `*` and `?` | Stay inside one folder. |
| `**` | Crosses folders. |
| `{a,b}` and `[abc]` | Work as usual. |
| `[id]` (two or more characters) | Also matches its own text, so `app/[id]/**` covers a Next.js or SvelteKit route folder named `[id]`. |
| `[a]` or `[!a]` (one character, or negated) | Only a class. |

**If a line cannot be read**, the lesson is **not applied** at all. It is not applied on a guess: it would lose its scope and apply everywhere. A line cannot be read when it has a trailing comma in a list, a missing quote, a `mode` that is not `remind`, `gate` or `block`, a value over several lines, or a deleted `status`, `mode`, `rule`, `scope` or `id` line. The other lines can be deleted without harm. When this happens:

- Session start tells you and Claude which lesson and which line.
- `nsit list` shows it under "Unreadable".
- The plugin never rewrites that file, so your edit stays as you wrote it.
- `nsit end` refuses to end it until the line is fixed.
- Fix the line and the lesson applies again by itself.

### Lesson ids are unique

Every lesson id is unique across active and archived lessons. Two branches that each recorded `L-0002`, once merged, or a lesson file you copied, would give two lessons one id. When that happens:

- The next session start renumbers the later lesson, by its `source.time` (ties: the file name), to the next free id. `nsit end`, `nsit add --supersedes` and `--update` do the same before they look an id up.
- The file is renamed with the same words. A `supersedes` or `superseded_by` link that both sides agree on follows it. A `renumber` line goes into `log.jsonl`.
- Session start says which lesson moved. Commit the renamed file.
- Every clone makes the same rename, so a teammate's identical commit merges cleanly.
- `nsit list` shows duplicates under "Duplicate ids" and changes nothing.

### Only you lift a gate or block lesson

Claude can end, rewrite or replace a `remind` lesson. A `gate` or `block` lesson is **yours**.

- If Claude runs `nsit end`, `nsit add --update` or `nsit add --supersedes` on one, the command refuses and changes nothing. Claude tells you why it thinks the lesson should go.
- The refused lift is kept in `.claude/nsit/lifts.json` (gitignored). Every session start names it to Claude and to you, with `nsit end L-0001 --because "..."`, until you end the lesson or change it. Nothing is written to the log or the lesson file.
- You lift it from your own terminal with `nsit end L-0001 --because "..."`, or by editing or deleting its file.
- Editing the file directly is left to Claude Code's own permissions and to your review of the diff (ADR 0012).

### Only what you type teaches

Claude Code also starts turns on its own: a background agent reporting back, another session's message, a message after a usage limit, a scheduled task or a `/loop` run. A message like that:

- is never saved as a turn,
- never becomes a lesson or a draft,
- never gets a nudge or a send-back,
- never goes to the model check,
- never counts as a repeated correction.

It still gets the task-scoped lessons that match its text. The pending message you typed is left alone while it arrives.

**How nsit tells (ADR 0009), in order:**

1. The `source` field of the hook payload, once Claude Code sends it.
2. A known wrapper at the start of the text (`<task-notification>`, `Another Claude session sent a message:`, ...).
3. The text of a scheduled prompt listed by this session's last `Stop`. Only SHA-256 hashes of these prompts are kept, in `.claude/nsit/.state/<session_id>/crons.json`.

Each message skipped adds one line to `.claude/nsit/.state/skipped.jsonl`: time, session, prompt id, kind and signal, never its text. If nothing says a message was not typed, it counts as typed. A bare `/loop` and scheduled tasks the plugin cannot see therefore still teach.

---

## Safety and privacy

- **Secrets are never kept.** Free text is redacted before it is written anywhere (keys, tokens and passwords become `[REDACTED:...]`). A lesson that still holds a secret is refused. Nothing is copied from conversation transcripts.
- **Instruction files are only fixed, never filled.** The plugin edits `CLAUDE.md` or `.claude/rules/` only to fix an existing line in place, through Claude's own Edit tool, so you approve each edit. It never adds a lesson to them.
- **The store never follows symlinks.** See [Symlinks](#symlinks).
- **Only you lift a gate or block.** See [above](#only-you-lift-a-gate-or-block-lesson).

### The model call

Phrase patterns miss lessons that are said in passing, so the plugin also asks a small model, in the background, whether each message you typed holds a lesson (ADR 0004).

| Question | Answer |
| --- | --- |
| **What is sent?** | Your message, after secret redaction, cut to 4000 characters, inside a short fixed instruction: answer `LESSON` or `NONE`. If you have skipped remarks, up to 20 of them go too (redacted when kept, cut to 300 characters each), so the judge can answer `RETURNING <n>` when you say one again (ADR 0010). **Nothing else:** no files, no lesson text, no conversation history, no tool output. A message that still looks like a secret after redaction is not sent, and neither is a blank one. |
| **Where does it go?** | The plugin runs `claude -p --model haiku --tools "" --setting-sources ""` on your machine, as a detached background process. This is Claude Code's own headless mode, with Haiku, through your existing Claude Code login. It runs from the system temp folder, not the project, and loads no settings, plugins, hooks or project files. The plugin has no server and no API key of its own. |
| **Why use it?** | On wording the patterns were not tuned on, the patterns caught 56–78% of lessons. Haiku caught all of them, at about $0.0002 per message. With skipped remarks attached it costs a few times that, still well under a cent. |
| **Does it slow me down?** | No. `UserPromptSubmit` starts the judge and returns at once. Its output is not attached to the hook. |
| **Does it change anything?** | No. The verdict is one word, kept in `.claude/nsit/.state/<session_id>/judge-<prompt_id>.json` (gitignored, cleared at session start). |
| **What does a verdict do?** | At `Stop`, a `LESSON` verdict (or a high-precision pattern) makes the plugin ask Claude once to record the lesson or run `nsit skip`. A `RETURNING` verdict does so even if Claude already skipped this turn, and quotes what you said the first time: the second telling is enough. Claude may still skip once it knows, and that skip is final. |
| **What if it is slow or offline?** | With no verdict, the plugin goes on the high-precision patterns alone. A judge that has not answered in 60 seconds is killed. `Stop` does not wait for the judge, so a reply that ends before it answers (a one-line answer, say) is not sent back. The late verdict still turns the remark into a draft at the session's next message or its end. |

**Environment variables:**

| Variable | Effect |
| --- | --- |
| `NSIT_JUDGE=off` | No model call at all. Lessons are caught by the patterns alone. |
| `NSIT_JUDGE='<shell command>'` | Replaces the judge. The command gets the judge prompt on stdin and prints `LESSON`, `NONE` or `RETURNING <n>`. |
| `NSIT_JUDGE_TIMEOUT=<seconds>` | Changes the 60-second timeout. |

---

## Size limits

Everything the plugin keeps, and everything it shows Claude, has a size limit. One pasted paragraph or one very broad lesson cannot fill the context.

**`nsit add` refuses, and writes nothing,** when a lesson goes over any of these:

| Field | Limit |
| --- | --- |
| `rule` | 300 characters |
| `why` | 600 characters |
| `until` (text, branch or path) | 200 characters |
| `target` | 80 characters |
| `source.by` | 40 characters |
| `scope.paths` | 20 entries |
| `scope.commands` | 10 entries |
| `anchors` | 20 entries |
| Any one list entry | 200 characters |

The refusal names each field, its length and the limit, so Claude can say it shorter. Nothing is cut silently.

**Other limits:**

- **Your words are clipped, not refused.** The part of your message kept as `source.words` is cut at 600 characters, like drafts and remarks.
- **What Claude is shown** is one short line per lesson (160 characters), and at most 5 lessons at a time. When more than 5 apply, the note lists 5 (the ones that just moved up a mode first) and says how many more.
- **`nsit list`** shows a rule cut at 80 characters and where it applies cut at 60. The lesson file keeps all of it. Its last section, "Ended", lists the 10 most recently ended or superseded lessons with the reason (cut at 60), then how many more are in `.claude/nsit/lessons/archive/`.
- **Lessons already on disk** with longer text are still read and applied, and shown cut the same way. The limits apply only when `nsit add` writes.

---

## Develop and test

| Command | What it does |
| --- | --- |
| `./check` | Checks the repo before hand-in: plugin validity, README, work log, secrets. Prints `PASS`, `WARN` or `FAIL` for each check. |
| `./try-plugin <folder>` | Starts Claude in another project with only this plugin loaded. |
| `cd tests && python3 -m unittest discover -s . -p 'test_*.py'` | Runs the whole test suite. |
| `python3 tests/measure_scale.py` | Prints hook timing and context size for a large ledger. |

`tests/ACCEPTANCE.md` lists which tests hold each requirement. The plugin code is in `solution/` (`bin/`, `hooks/`, `lib/`, `skills/`).
