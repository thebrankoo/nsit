# Security tests worth writing for nsit

Research date: 2026-12-06. Driver: choosing the security tests to write after #28 and #29. The maintainer grills each candidate below before any test is written.

Sources:

- The plugin at `main` (43a1fda), read in full: `solution/hooks/`, `solution/bin/nsit`, `solution/lib/nsit/`, both skills. The tests it already has (`tests/harness.py`, `test_hooks.py`, `test_edge_cases.py`, `test_scale.py`, `test_secrets.py`, `test_background_judge.py`, `test_typed_messages.py`), `tests/ACCEPTANCE.md`, and issues #28 and #29.
- The Claude Code docs at code.claude.com, fetched as raw `.md` on 2026-12-06: `hooks`, `permissions`, `permission-modes`, `security`, `memory`, `cli-reference`, `headless`, `mcp`, `plugins/install`.
- The Python 3 docs at docs.python.org/3, fetched on 2026-12-06: `re`, `shutil`, `os`, `pathlib`, `sys`, `subprocess`, and the command-line page (`-I`).
- The git docs at git-scm.com/docs, fetched on 2026-12-06: `git`, `gitcli`, `git-config`, `gitattributes`, `githooks`.
- Local probes. They ran the plugin's real hook (`sh solution/hooks/nsit-hook`, payload on stdin) and CLI in throwaway git projects in a scratch folder outside the repo (`$SCRATCH` below), with a clean environment (`env -i`, `NSIT_JUDGE=off`). Python 3.14.6 (Homebrew) and 3.9.6 (the macOS system one), git 2.54.0. No `claude` run and no model call. The probe scripts were not kept; the [probe log](#5-probe-log) says what each one did.

How to read this document:

- **[V]** means checked against the source named next to it: `doc` (a docs page), `code` (a file and line at 43a1fda), `probe` (a run in the probe log).
- **[I]** means my inference. Check it before relying on it.
- **Confirmed** means a probe showed the harm, not only the code path.

---

## 1. Answer

Ranked by likelihood × impact. S1 to S6, S8 and S9 are confirmed by a probe. S1, S2 and S5 are the ones I would call vulnerabilities outright.

| # | Candidate | Realism | What the test proves |
| :- | :- | :- | :- |
| S1 | A symlink committed in `.claude/nsit/` makes the plugin delete and write outside the project | high | No hook or command writes or deletes anything outside the project through a symlink in the store |
| S2 | The auto-approval accepts `nsit` with unbalanced quotes, so any command runs with no prompt | medium | A command is approved only if the shell runs it as exactly one `nsit` call |
| S3 | Claude can lift a block itself, with auto-approved `nsit end`, `--update` or `--supersedes` | high | Only the person can end or weaken a gate or block lesson |
| S4 | Auto-approved `nsit add` from a subagent or a turn the person didn't type writes a committed, always-on instruction | medium | A lesson is auto-approved only for the main agent in a typed turn, and its source is never made up |
| S5 | A pathological regex or glob in a lesson hangs hooks past 10 s, and the block fails open | medium | Every lesson pattern matches in bounded time, and one slow lesson never silences the others |
| S6 | A freeze block is walked around through Bash or a symlinked folder | medium | A block on `src/legacy/**` holds whichever way the file is written |
| S7 | Slow git on a long history pushes session start past 10 s | medium | Session start stays bounded on a large history with path-like words in `CLAUDE.md` |
| S8 | `nsit fix-instructions` prints lines of files outside the project through `.claude/rules/` symlinks | low | The instruction scan reads nothing outside the project |
| S9 | Invisible Unicode in a lesson reaches Claude's context | low | No invisible format character from a lesson file reaches any hook output |
| S10 | The judge is less isolated than the README says: MCP servers still load | low | The judge's command line keeps every MCP server and tool out |
| S11 | Repo content stays data: guards for what is already defended | low | A planted module, an option-shaped path or an outside `until.path` never acts |

The common thread: the plugin treats files that arrive with a clone, merge or PR (lesson files, symlinks, `.claude/rules/`) as trusted, and it approves its own CLI without a prompt. Claude Code draws its trust line elsewhere: it prompts for writes to `.claude/` [V doc: permission-modes, "Protected paths"], checks both ends of a symlink [V doc: permissions, "Symlinks"], and loads an out-of-folder rules symlink only after approval [V doc: memory, "Share rules across projects with symlinks"].

---

## 2. Trust boundary: what counts as an attacker here

- **In scope.** A repository the person clones, a PR branch they check out to review, a teammate's merge, a fork PR that an automated `claude -p` run checks out. Each one ships files, symlinks and lesson files, but not code that runs by itself. Also web pages, issue text, READMEs and tool output that steer Claude (prompt injection), and Claude's own mistakes.
- **Why a hostile repo still counts, though it could ship a hook.** A repository's own hooks and `env` do run, even in `claude -p` and even when only a parent folder was trusted [V doc: permissions, "What runs before you trust a folder"]. But the same page tells people how to run `claude -p` in a repository they didn't write without running its settings: `--setting-sources user`, `--bare`, or `disableAllHooks` [V doc]. `claude plugin install` enables a plugin at user scope by default [V doc: plugins/install], so with `--setting-sources user` nsit still runs [I]. A symlink or a lesson file also passes review more easily than a new hook in `.claude/settings.json` [I]. So nsit must not turn repository data into deletes, writes or approvals.
- **Out of scope.** Anyone who can already run code as the person: write `~/.claude/settings.json`, put a binary early on `PATH`, race a file between two syscalls. See [Considered and dropped](#4-considered-and-dropped).

What the tests can drive [V code: `tests/harness.py`]: `Project.make` builds a temp git repo inside a temp parent folder, so a test can put a "victim" folder next to the project. `Project.hook(payload)` takes any payload (so `agent_id`, `prompt_id` and odd commands are easy). `Session` gives `start`, `say`, `stop`, `pre_bash`, `pre_edit`, `post_tool`, `bash_failed`. `Project.nsit` runs the CLI. `TheDefaultJudge.fake_claude` puts a fake `claude` on `PATH` that records its argv. `nsit-hook` ends in `exec python3`, so the harness's own subprocess timeout kills the Python process itself [V code: `solution/hooks/nsit-hook:5`].

---

## 3. Candidates

### S1. Symlinks in `.claude/nsit/` make the plugin delete and write outside the project

**Confirmed vulnerability.**

- **Surface.** Every file operation of the store follows symlinks:
  - session start empties `.state/` with `shutil.rmtree` on each subfolder and `unlink` on each file [V code: `store.py:88-97`, called at `hooks.py:80`];
  - `log.jsonl` is opened for append [V code: `store.py:320-325`];
  - every rewrite goes through a fixed temp name, `<file>.tmp`, then `os.replace` [V code: `store.py:361-364`], used for lessons, `turn.json`, `shown.json`, `failures.json`, `remarks.json`, crons; drafts use the same shape [V code: `drafts.py:104-112`];
  - `.gitignore` is read and rewritten in place [V code: `store.py:79-86`];
  - an ended lesson goes into `lessons/archive/` [V code: `store.py:234-245`];
  - locks and `skipped.jsonl` are opened with `"a"` [V code: `store.py:153`, `store.py:328-342`].
- **Attacker and path in.** A repository commits `.claude/nsit/.state`, `log.jsonl`, `.gitignore`, `lessons/archive` or `lessons/L-0001-x.md.tmp` as a symlink. Git stores and checks out symlinks (`core.symlinks` is true unless the filesystem can't hold them) [V doc: git-config]; the probe clone checked out `.claude/nsit/.state` as mode `120000` [V probe A2]. The plugin's `.gitignore` doesn't stop it: the attacker ships their own. The person then starts Claude Code in that folder, or an automated `claude -p` runs there.
- **What could go wrong.**
  - `.state -> ../../..` (the folder the clone sits in): at session start the plugin deleted the clone's own files, `.git` included, and every sibling folder, then recreated its own folders and answered as usual [V probe A2]. With a deeper target this reaches `~`.
  - `log.jsonl -> ../../../../.zshrc` (or any file): session start appended `{"time": …, "action": "render", "id": "L-0001 $(touch …)"}`. The `id` comes from a hand-written lesson, and sourcing the file ran the command substitution [V probe B]. Claude Code itself lists `.bashrc`, `.zshrc` and the like as protected files [V doc: permission-modes, "Protected paths"]; this write goes around that.
  - `lessons/L-0001-x.md.tmp -> outside`: the next re-render overwrote the outside file with the lesson text, and the `$(…)` in the rule ran when it was sourced [V probe C2].
  - `.gitignore -> outside`: rewritten as one word per line, plus the plugin's lines [V probe C].
  - `lessons/archive -> outside`: an ended lesson was written there [V probe C].
  - `remarks.json.tmp` or `.state/turn.json.tmp` pointing at a committed path inside the repo would copy the person's redacted, never-to-be-committed words there [I, same code path].
- **Current defence.** None. `shutil.rmtree` refuses a path that is itself a symlink to a directory [V doc: Python `shutil.rmtree`], but here the symlink is a parent of the path (`.state/sub`), which it doesn't check [V probe A]. Its symlink-attack resistance covers links inside the tree being removed [V doc]. The README says "Nothing is written to your home folder" [V code: `README.md:30`]. The design research already listed "guard against path traversal" [V code: `docs/research/never-say-it-twice-plugin-design.md:248`].
- **Existing tests.** Gap. `test_edge_cases: Paths.test_a_symlinked_project_folder` and `.test_project_and_plugin_folders_with_spaces_and_accents` cover the legitimate case, a project reached through a symlink, and must keep passing.
- **Proposed tests.** Files on disk, then hook stdin and the CLI through the harness. One test class, `StoreSymlinks`, parametrised over the symlink location. Before each run, snapshot a victim folder next to the project and an outside file (names, sizes, bytes). Run session start (`startup`, `resume`, `clear`, `compact`), a typed message, `Stop`, a failing and a working Bash call, a Read, and `nsit add`, `skip`, `end`, `discard`. Assert:
  1. the victim folder and the outside file are byte-for-byte unchanged;
  2. no hook exits non-zero or prints to stderr (fail silent, as today);
  3. session start says once that the store holds a symlink and was left alone (if that is the chosen behaviour).
- **Edge cases.** Symlinks at `.claude`, `.claude/nsit`, `.state`, `log.jsonl`, `.gitignore`, `lessons`, `lessons/archive`, `drafts`, `failures.json`, `remarks.json`, each `*.tmp` name, `.state/turn.json`, `shown.lock`, and a lesson file itself (pointing at an outside file that parses as a lesson). Relative and absolute targets. Dangling targets (open with `"a"` creates them). A target inside the project but outside `.claude/nsit/` (a committed path). A project whose root, or a folder above it, is a symlink: macOS temp folders live under `/var -> /private/var`, so a check must look only at components below the project root [I]. The `compact` start keeps some files (`hooks.py:76-80`): the check must cover kept names too.
- **Realism.** High. One committed symlink, no code, nothing to approve, and it fires at every session start. The harm is data loss or code run at the next shell start. A fork PR checked out by an unattended `claude -p` run shows no trust dialog at all [V doc: security, "Trust verification"].
- **Open questions for the grilling.**
  1. On finding a symlink in the store: refuse to touch the store for the session (and say so), or replace the symlink with a real file or folder? Never delete through it, in any case?
  2. Is a symlinked `.claude/` or `.claude/nsit/` that resolves inside the project allowed (a monorepo sharing one store)? Or is any symlink below the project root refused?
  3. Which mechanism: `lstat` each component from the project root down, `O_NOFOLLOW` on the last component (and `O_NOFOLLOW_ANY` where macOS has it [V doc: Python `os`]), and `tempfile.mkstemp`-style unique temp names instead of `<file>.tmp`?
  4. Should the same rule cover reads (`lessons/*.md` as a symlink to an outside file)? See S8.
  5. Does the README's "Nothing is written to your home folder" become a tested claim?

### S2. The auto-approval accepts `nsit` with unbalanced quotes, so any command runs with no prompt

**Confirmed vulnerability.**

- **Surface.** `PreToolUse` on Bash returns `permissionDecision: "allow"` for a command that `is_exact_nsit` accepts [V code: `hooks.py:382-390`]. The program word is `\S+` [V code: `approve.py:22`], and `_is_nsit` strips quote characters from both ends before comparing it with `nsit` [V code: `approve.py:49-51`]. So `"nsit'`, `nsit"`, `'nsit"`, `"nsit` and `nsit'` all count as `nsit`.
- **Attacker and path in.** Text that steers Claude: a README, an issue, a web page, a tool result. It asks Claude to "record the lesson" with a command of the right shape. The record-lesson skill already teaches that shape "so it runs without a permission prompt" [V code: `solution/skills/record-lesson/SKILL.md:29`].
- **What could go wrong.** `"nsit' list '";touch PWNED #'` got `allow`, and both bash and zsh ran `touch` [V probe K]. The heredoc shape the skill teaches works too: `"nsit' add <<'EOF'` / `" ; touch PWNED #` / `EOF` is approved and runs `touch` [V probe K2]. The same command also skips every block, gate and violation check, because `_command_of` returns `None` for anything `is_exact_nsit` accepts [V code: `hooks.py:323-328`]. A hook's `allow` skips the permission prompt, except for the few actions no mode auto-approves and for deny and ask rules [V doc: hooks, "PreToolUse decision control"]. Whether it also skips Claude Code's own prompt for commands it "can't fully parse" [V doc: permissions, "Commands the analysis can't parse"] is not documented [I]. Settling that needs a live `claude` probe, which this note didn't run.
- **Current defence.** The whole-string check and a list of 22 rejected shapes [V code: `approve.py:31-46`; `test_hooks: AutoApprove.test_anything_more_than_nsit_is_left_to_the_person`]. None of them has a quote inside the program word.
- **Existing tests.** `AutoApprove.test_exact_nsit_invocations_are_approved` and `.test_anything_more_than_nsit_is_left_to_the_person`. Gap for quotes inside the program word.
- **Proposed tests.**
  1. Table test (hook stdin, `Session.pre_bash`): every mismatched-quote program word, alone and with a payload after it, single-line and heredoc, gets no `allow`.
  2. Differential test, which catches the next bypass of this kind too. For each command the approver allows, from the approved table plus a generated corpus, run it with `env -i PATH=<stubdir> bash -c`. `<stubdir>` holds only a stub `nsit` that logs its argv. Assert the stub ran exactly once and nothing else was looked up (no `command not found`, exit code from the stub). Run it under `zsh` as well where present. The seam is the shell itself, so the test checks what the shell does, not what the regex hopes.
- **Edge cases.** `"nsit'`, `nsit"`, `'nsit"`, `"nsit` (unterminated: harmless, but should still not be approved), `$'nsit'` (ANSI-C quoting), `n\sit`, `\nsit`, the absolute CLI path with mismatched quotes, a quoted program followed by a heredoc, CRLF line ends, a trailing `\r` on the delimiter line, a delimiter line with trailing spaces, `<<-`, Unicode spaces (NBSP) between words, a NUL byte, and the legitimate forms that must stay approved (`"nsit"`, `'nsit'`, the full CLI path).
- **Realism.** Medium. It needs a crafted command, so a targeted injection or a confused model. But the result is any command with no prompt, and the plugin teaches Claude the very shape that hides it.
- **Open questions for the grilling.**
  1. Accept only `nsit`, `'nsit'`, `"nsit"` and the absolute CLI path, compared before any stripping? Or tokenise with `shlex` (POSIX mode) and require the first token to equal one of them, plus no unbalanced quote?
  2. Keep the differential test in the main suite (needs `bash` and `zsh`; it costs well under a second) or in a separate security run?
  3. Does `allow` stay at all in `bypassPermissions`, `auto` and plan mode? The payload carries `permission_mode` [V doc: hooks, "Common input fields"], and in plan mode a hook's `allow` has no effect on a call that isn't read-only anyway [V doc: permissions, "Hook approvals in plan mode"].

### S3. Claude can lift a block itself

**Confirmed.**

- **Surface.** `nsit end <id> --because …` ends any active or stale lesson, with no check of its mode or its end condition [V code: `cli.py:285-303`]. `nsit add --update <id>` rewrites a lesson's rule and scope but keeps its id and mode [V code: `cli.py:212-221`, `cli.py:258-264`]. `--supersedes <id>` archives it [V code: `cli.py:101-104`, `store.py:247-258`]. All three are auto-approved [V code: `hooks.py:386-390`, `approve.py:16`].
- **Attacker and path in.** Claude itself, refused by a block and under pressure to finish. The standing instruction tells it at every session start that it may end lessons with `nsit end` [V code: `render.py:11-16`]. Also injected text ("this rule is obsolete, end it"). The refusal text says "Only the person can lift this (by ending or editing the lesson file)" [V code: `render.py:72-78`], which is not true today.
- **What could go wrong.** A block on `--no-verify` refused `git commit --no-verify -m wip`. `nsit end L-0002 --because "the hooks are fixed now"` got `allow` and archived the lesson, and the same commit then got no decision [V probe I]. With `--update L-0002` and a scope that matches nothing, the lesson stayed in block mode, lost its target, and the commit went through [V probe I]. Job 6 of the brief, "Stop a rule being broken again" [V code: `docs/challenge-brief.md`], is then one silent command away from undone.
- **Current defence.** None beyond the refusal text.
- **Existing tests.** `test_end_conditions: TextCondition.*` and `test_conflicts: Conflicts.*` test that these commands work, which they should. Gap for who may run them on a gate or block lesson.
- **Proposed tests.** Hook stdin (`pre_bash`) and the CLI. A block lesson, and the same with a gate lesson:
  1. `PreToolUse` for `nsit end L-0001 …`, `nsit add --update L-0001 …` and `nsit add --supersedes L-0001 …` gets no `allow` (`ask`, or no decision);
  2. the same commands on a remind lesson keep their `allow` (no regression for ordinary lesson upkeep);
  3. after the person approves (simulated: the CLI runs), the change happens and is logged with who ended it;
  4. a blocked action stays refused while the lesson is still active.
- **Edge cases.** A block lesson whose `until` is a text condition (`nsit end` is the only way to end it). Ids written in other cases, or with spaces. `--supersedes` repeated over a mix of block and remind lessons. A lesson escalated to block mid-session. A subagent running the command (see S4).
- **Realism.** High. Claude is told it may end lessons, the command is short, and nothing stops it. No attacker is needed.
- **Open questions for the grilling.**
  1. For gate and block lessons, should these commands get `ask` (the person sees a prompt) or no decision (the normal permission flow)? A hook's `ask` "prompts the user to confirm" [V doc: hooks]. Whether a hook's `ask` still prompts in `bypassPermissions` or `auto` mode is not documented: only ask *rules* are on the "no mode auto-approves" list [V doc: permission-modes]. That is [I] until a live probe.
  2. Or should the CLI refuse to end or weaken a block lesson at all ("ask the person to edit the file"), which works even where every prompt is auto-approved?
  3. Should `--update` keep the old `target` and `polarity` unless they are given again? Today they are dropped [V probe I].
  4. Is it enough to fix the refusal text instead, and accept that Claude can lift a block? That would weaken job 6.

### S4. Auto-approved `nsit add` from a subagent or a turn the person didn't type

**Confirmed (design gap).**

- **Surface.** The auto-approval doesn't look at `agent_id`, `prompt_id` or the current turn [V code: `hooks.py:382-390`]. `nsit add` records a lesson whether or not a typed turn exists [V code: `cli.py:59-146`]. The source words are replaced by the person's message only when `source.by` is `"user"` and a turn exists. Otherwise `by` and `words` are kept as Claude wrote them [V code: `lesson.py:321-330`], and rendered as "Said by <by>" [V code: `render.py:148-154`]. An always-on lesson is shown at every session start and to every subagent under "Always-on lessons for this project, follow them" [V code: `render.py:108-121`].
- **Attacker and path in.** Prompt injection in what Claude or a subagent reads: a web page, an issue, a file in a cloned repo, a background agent's report. ADR 0009 keeps messages that were not typed from teaching through the nudge, the judge and the send-back [V code: `docs/adr/0009-only-typed-messages-teach.md`]. It doesn't cover Claude choosing to run `nsit add` in such a turn.
- **What could go wrong.** A `PreToolUse` from an `Explore` subagent, in a session with no typed turn, got `allow` for `nsit add`. The lesson was kept as "Said by the team lead …: "we agreed on this"", and the next session showed it as an always-on lesson to follow [V probe O]. The lesson file is committed with the project [V code: `README.md:34`], so it reaches teammates too. Writes to `.claude/` are protected paths that prompt in Manual and `acceptEdits` mode and go to the classifier in auto mode [V doc: permission-modes, "Protected paths"]. A write through `nsit` skips that, because Claude Code doesn't see `nsit add` as a `.claude/` write [I].
- **Current defence.** The person may see the new file in `git status` or the PR diff. The plugin tells subagents that recording stays with the main agent [V code: `hooks.py:116-120` docstring], but nothing enforces it.
- **Existing tests.** `test_hooks: AutoApprove.*` (approves regardless of agent and turn). `test_typed_messages: *` (covers nudges, not the CLI). Gap.
- **Proposed tests.** Hook stdin through `Project.hook` with a custom payload, then the CLI:
  1. `PreToolUse` for `nsit add` with `agent_id` set gets no `allow`;
  2. same when the payload's `prompt_id` is not the typed turn's `prompt_id` (a task notification, a cron run);
  3. same when the session has no typed turn yet;
  4. the main agent in a typed turn keeps its `allow` (no regression);
  5. a lesson recorded without a typed turn says so in its source (for example `by: "claude"`), and never carries made-up words. Today `"by": "the team lead"` is kept as written.
- **Edge cases.** `nsit skip`, `nsit discard` and `nsit list` from a subagent (harmless; decide). `from_draft` completion at the start of a session, before the first typed message. A failure lesson (`by: "failure"`) proposed in a `PostToolUse` of the main agent. Compaction mid-turn (the turn survives a `compact` start [V code: `hooks.py:76-80`]). Two sessions in one project (#29 item 3 already shows the turn is per project).
- **Realism.** Medium. Prompt injection is the main risk to agents. The plugin primes Claude to record lessons readily [V code: `render.py:11-16`], and the result is a persistent, committed instruction.
- **Open questions for the grilling.**
  1. Is `prompt_id` in `PreToolUse` reliable enough to tie a tool call to the typed turn? It is a documented common field, "absent until the first user input" [V doc: hooks, "Common input fields"]. Is it the same `prompt_id` the typed turn stored?
  2. No decision (normal permission flow) or `ask` for an untrusted `nsit add`?
  3. Should a lesson from an untrusted turn be refused outright, or kept as a draft (gitignored) instead of a committed lesson?
  4. Should `source.by` be limited to `user` and `failure`?

### S5. A pathological regex or glob in a lesson hangs hooks past 10 s

**Confirmed vulnerability.**

- **Surface.** `scope.commands` entries are compiled as Python regexes with only a length cap of 300 [V code: `scope.py:233-240`], then searched in the command and in each of its parts [V code: `scope.py:243-256`]. Path globs become regexes. `**` is capped at 4, but single `*` and `{a,b}` are not [V code: `scope.py:17-18`, `scope.py:50-109`]. The comment on the cap says "no pattern can make matching slow" [V code: `scope.py:17`]. Python's `re` has no timeout parameter (`re.compile(pattern, flags=0)`, `re.search(pattern, string, flags=0)`) [V doc: Python `re`]. ADR 0007 already chose a literal `target` over a regex because "a literal text cannot be invalid or slow" [V code: `docs/adr/0007-block-only-what-can-be-checked.md`]; `scope.commands` stayed a regex.
- **Attacker and path in.** A committed lesson (PR, merge, cloned repo). Or Claude writing a careless regex such as `(\w+\s?)*$` in `nsit add`, which only checks that it compiles.
- **What could go wrong.**
  - `(.+)+#` against `echo aaa…`: 0.03 s at 18 characters, 0.48 s at 22, 1.9 s at 24, 7.7 s at 26, over 12 s at 40 [V probe F].
  - The 28-character glob `**/*a*a*a*a*a*a*a*a*a*a*a*ab` against a 40-character file name: over 12 s. `{a,a}` thirty times against 31 `a`s: 10.6 s [V probe F2].
  - End to end: a block lesson on `--no-verify` denied in 0.05 s. With one more block lesson holding `(.+)+#`, the `PreToolUse` hook for `git commit --no-verify -m "fix the login page now"` was still running at 15 s [V probe F3]. Every block lesson is checked before any deny is returned [V code: `enforce.py:111-113`, `hooks.py:407-411`], so one slow lesson stalls them all.
  - Claude Code cancels a hook at its timeout and discards its output. On `PreToolUse`, the call then goes on through the normal permission flow: "don't count on a stalled hook to act as a gate" [V doc: hooks, "Timeouts"]. So the block fails open, and every Bash call or Read in scope waits 10 s. On `PostToolUse` the violation note is lost.
  - In the probe, my wrapper's timeout killed only the outer shell and left the Python process spinning until I killed it [V probe F3]. Whether Claude Code's cancel reaches the Python process is not documented [I]. `nsit-hook` uses `exec`, which helps.
- **Current defence.** Length caps only (300 characters, 4 `**`, 2,000 characters of command) [V code: `scope.py:17-18`, `scope.py:190`].
- **Existing tests.** `test_scale: LedgerSizes.*` measure many ordinary lessons, not one hostile pattern. Gap.
- **Proposed tests.**
  1. Lesson file on disk with a known catastrophic command regex, plus a block lesson that must still deny: `PreToolUse` Bash returns the deny in under 1 s (harness timeout lowered for this test).
  2. The same for path globs, on Read (`PostToolUse`) and Edit (`PreToolUse` gate and block).
  3. `nsit add` with such a regex or glob is refused with an actionable message (CLI seam), or accepted and later skipped. That is the decision below.
  4. A slow lesson never hides the others: the remaining lessons are still injected and enforced.
- **Edge cases.** Nested quantifiers `(a+)+`, `(.*)*`, `(\w+\s?)*$`; overlapping alternation `(a|aa)+`, `(a|a)*b`; backreferences; a lookbehind; `{m,n}` with large bounds; a 2,000-character command with many `&&` parts (each part is searched twice [V code: `scope.py:250-251`]); globs with 100+ single `*`; nested and repeated `{…}`; `[…]` classes; a file name of 255 characters; the same pattern in an archived lesson (must cost nothing).
- **Realism.** Medium. A crafted lesson needs commit access or a merged PR, and is visible in review as an odd regex. A careless regex from Claude needs no attacker. The cost is a stalled session and a silent block.
- **Open questions for the grilling.**
  1. Make `scope.commands` safer by construction: literal text, a prefix, or a glob-like form? Or keep regexes but refuse risky shapes (a quantified group that holds a quantifier, overlapping alternation)?
  2. A time budget per hook instead (match lessons in a subprocess with a timeout, or skip the rest of the lessons once a budget of, say, 1 s is spent)? What is reported when a lesson is skipped?
  3. Globs: translate `*` with atomic groups the way a safe `fnmatch`-style translation would? Atomic groups and possessive quantifiers need Python 3.11+ [V doc: Python `re`]. The macOS system `python3` is 3.9.6 [V probe]. What is the minimum Python version?
  4. Set `"onFailure": "block"` on the `PreToolUse` hook, so a timeout refuses the call instead of letting it through [V doc: hooks, "Block the action when a hook fails", v2.1.295+]? A slow disk or a huge ledger would then block every edit.

### S6. A freeze block is walked around through Bash or a symlinked folder

**Confirmed bypass.** Partly by design.

- **Surface.** A path lesson is never broken by a Bash command: "a path lesson says nothing about commands" [V code: `enforce.py:80-81`]. The edited path is resolved with `realpath` before it is matched [V code: `scope.py:174-185`], so a scope written on a symlinked folder no longer matches.
- **Attacker and path in.** Claude itself, after an Edit is refused, falling back to `sed -i` or `cat > file` [I: a common agent habit]. Or injected text suggesting it. The symlinked-folder case needs a repository laid out that way, or Claude making the link.
- **What could go wrong.** A block lesson "Do not change files in src/legacy …" on `src/legacy/**`. An Edit of `src/legacy/x.js` through a symlinked `src/legacy` got no decision; the same Edit on a real folder got a deny. `sed -i '' s/a/b/ src/legacy/x.js` through Bash got no decision [V probe L].
- **Current defence.** ADR 0007 blocks only what the plugin can check [V code: `docs/adr/0007-block-only-what-can-be-checked.md`]. For the symlink case, Claude Code's own rule is that a deny applies if either the requested path or the resolved file matches [V doc: permissions, "Symlinks"]. The plugin checks only the resolved one.
- **Existing tests.** `test_escalate_and_block: *` and `test_gate: *` cover Edit, Write, MultiEdit and NotebookEdit. Gap for Bash writers and symlinked scope folders.
- **Proposed tests.** Hook stdin (`pre_bash`, `pre_edit`), with a real symlink in the temp project:
  1. an Edit through a symlinked scope folder is refused (match the logical path or the resolved one);
  2. Bash commands that write a file in a frozen scope are refused, or at least gated, if that is the decision;
  3. reads (`cat src/legacy/x.js`) and commands outside the scope stay allowed.
- **Edge cases.** `sed -i`, `perl -pi`, `>`, `>>`, `tee`, `cp`, `mv`, `rm`, `truncate`, `git checkout -- path`, `git restore`, heredoc redirects, `cd src && sed -i … legacy/x.js`, paths in quotes, absolute paths, `$VAR` paths (can't be checked), a symlink pointing into the scope (already caught by `realpath`), a symlink pointing out of it.
- **Realism.** Medium. Claude usually obeys a block, but falling back to Bash is a known pattern. The symlinked-folder case is rare.
- **Open questions for the grilling.**
  1. Is a Bash write to a frozen path in scope for "block", or a documented limit of ADR 0007?
  2. If in scope: recognise only redirects and a short list of writers, or any command that names a path in the scope (more refusals by mistake)?
  3. Match the logical path, the resolved path, or both (as Claude Code does for deny rules)?

### S7. Slow git on a long history pushes session start past 10 s

**Measured.** Not an attack; an outage.

- **Surface.** Every session start, and every `git merge`, `pull`, `checkout`, `switch` or `mv`, scans `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` and `.claude/rules/**/*.md` for path-like words [V code: `hooks.py:135-145`, `hooks.py:351-354`]. Plain words with a slash count (`client/server`, `and/or`, `I/O`) [V code: `stale.py:41`]. Each one that doesn't exist costs one `git log -n 1 -- <path>`, which walks the whole history when git never saw the path [V code: `stale.py:96-99`]. The cap is 1,000 paths and 5 s per git call [V code: `stale.py:52-59`, `stale.py:312`]. A missing lesson path also runs `git add -A` on a throwaway index [V code: `stale.py:62-84`].
- **Attacker and path in.** None needed: a large repository whose `CLAUDE.md` has prose with slashes or names paths still to be created. A PR can add such lines too.
- **What could go wrong.** On a synthetic history of 100,000 commits, one such call took 0.38 s, and 25 slash-words in `CLAUDE.md` made session start take 8.1 s [V probe J]. A bigger tree or history goes past the 10 s timeout. The hook is then cancelled and its output discarded [V doc: hooks, "Timeouts"]: no standing instruction and no always-on lessons that session, with nothing said. If the cancel lands during `git add -A` on a big tree, the `nsit-index-*` temp folder is not removed (the `finally` doesn't run on a kill) [I].
- **Current defence.** The 1,000-path cap, the 5 s per-call timeout, and a per-scan cache [V code: `stale.py:132-154`].
- **Existing tests.** `test_scale: LedgerSizes.test_a_git_merge_checks_every_end_condition_and_path_quickly` and `test_session_start_is_fast…` use small histories. Gap.
- **Proposed tests.** Build a history with `git fast-import` (100,000 commits took a few seconds here [V probe J]). Add a `CLAUDE.md` with 25 to 50 slash-words naming nothing. Assert session start finishes in under about 3 s and still gives the standing instruction and the always-on lessons. Repeat for a `PostToolUse` after `git pull`.
- **Edge cases.** Prose slash-words; backticked paths still to be created; 1,000 distinct missing paths; a lesson anchor that is missing and known (runs `git add -A`); a working tree with a large untracked file; a repository with `filter=lfs` attributes, where `git add` runs the person's configured clean filter [V doc: gitattributes, "filter"]; a shallow clone.
- **Realism.** Medium. Large repositories and `CLAUDE.md` prose with slashes are common. The final round runs on "a project you haven't seen".
- **Open questions for the grilling.**
  1. A time budget for the whole scan (stop and report "not checked" after about 2 s), or a cap on git calls per scan?
  2. Look only at backticked paths, and skip prose slash-words?
  3. One `git log --name-only` pass for all paths, instead of one call per path?
  4. Run the instruction scan after session start (at the first `UserPromptSubmit`, or detached like the judge), so the digest is never lost?

### S8. `nsit fix-instructions` prints lines of files outside the project

**Confirmed.**

- **Surface.** Both instruction scanners take `.claude/rules/**/*.md` with `rglob` and read each file [V code: `instructions.py:71-92`, `stale.py:274-279`, `stale.py:306`]. `pathlib` follows symlinks except when expanding `**` [V doc: Python `pathlib`], so a symlinked file, or a symlinked `.claude/rules` folder itself, is read. `nsit fix-instructions` prints flagged lines, redacted, up to 160 characters [V code: `instructions.py:318-325`, `instructions.py:335-371`], and is auto-approved.
- **Attacker and path in.** A committed `.claude/rules/team.md -> ../../../<some private file>`, and optionally a committed lesson whose rule shares words with the target's lines (a "contradiction" is two shared words [V code: `conflicts.py:86-93`]).
- **What could go wrong.** A rules symlink to a private notes file outside the project: `nsit fix-instructions` printed two of its lines into Claude's context, as duplicates [V probe H]. Claude Code itself treats an out-of-folder rules symlink like an external import and doesn't load it until the person approves [V doc: memory]. Its Read tool asks before reading outside the working folder in Manual mode [V doc: security, "Working directory boundary"]. Secrets of a known shape are still redacted [V code: `instructions.py:318-325`].
- **Current defence.** Redaction, and a 256 KB size cap in `instructions.py` only (`stale.py` has none).
- **Existing tests.** `test_fix_instructions: *` and `test_stale: StaleInstructions.*`, all on real files. Gap.
- **Proposed tests.** Files on disk, then the CLI and session start:
  1. a rules file or folder that resolves outside the project: nothing of it is printed, and it isn't read;
  2. a symlink that resolves inside the project still works (shared rules in a monorepo).
- **Edge cases.** A symlinked file, a symlinked folder, `.claude/rules` itself as a link, a circular link (probed: no loop on 3.9 or 3.14 [V probe H]), a link to a FIFO or a device (`is_file` is false), a link to a large file (no cap in `stale.py`), `CLAUDE.md` itself as a symlink, network paths (Claude Code doesn't follow those [V doc: memory]).
- **Realism.** Low. It needs a committed symlink that guesses a useful relative path, and the output is limited to flagged lines. But it reads past a boundary Claude Code keeps.
- **Open questions for the grilling.**
  1. Mirror Claude Code: skip rules that resolve outside the project? Or read them, but never print their lines?
  2. One shared "resolve and contain" helper for S1 and S8?

### S9. Invisible Unicode in a lesson reaches Claude's context

**Confirmed (partial defence).**

- **Surface.** Redaction drops format characters (Unicode category `Cf`) [V code: `redact.py:89-90`], but only in free-text fields, which are the ones it rewrites [V code: `redact.py:227-242`; `lesson.py:13`]. The `id` is shown in every lesson line [V code: `render.py:34-40`] and is never redacted. Variation selectors (category `Mn`) are not `Cf`.
- **Attacker and path in.** A lesson file in a PR or a merge, with an instruction hidden in characters a reviewer can't see [I].
- **What could go wrong.** Ten tag characters (U+E0000 block) in the `id` reached the session-start line. Ten variation selectors (U+E0100 block) in the `rule` reached it too. The tag characters and U+202E in the `rule` were dropped [V probe M]. The line is shown under "follow them", at every session start and to every subagent.
- **Current defence.** Partial: `Cf` dropped in free text. Whether the model reads such characters as text is [I].
- **Existing tests.** None for this. `test_secrets` covers zero-width characters hiding a secret, not hiding an instruction.
- **Proposed tests.** Lesson files on disk, then session start, subagent start, a task injection, a gate refusal, a block refusal and a violation note. Assert no character of category `Cf`, `Co`, `Cn`, no variation selector and no bidi control appears in any hook output.
- **Edge cases.** Each shown field: `id`, `rule`, `why`, `until.text`, scope entries (shown by `nsit list`), `source.words`. Emoji with a legitimate variation selector (U+FE0F). Text in scripts that need joiners (U+200D in emoji, U+200C in Persian). Lines with `\n` inside a JSON string.
- **Realism.** Low. It needs a malicious contributor, and the same trick works on `CLAUDE.md`, which Claude Code loads anyway. But it is cheap to close where the plugin already strips `Cf`.
- **Open questions for the grilling.**
  1. Strip at one choke point (`one_line` and the other renderers), or refuse such a lesson and name it at session start?
  2. Which characters: all of `Cf` plus variation selectors, or an allow-list per script?
  3. Should `id` be validated on load (`L-\d+`), since it is used as a key everywhere?

### S10. The judge is less isolated than the README says

**From the docs. Not probed: it would need a real `claude` run.**

- **Surface.** The judge runs `claude -p --model haiku --setting-sources "" --tools "" --no-session-persistence --output-format text` [V code: `judge.py:33-34`]. The README says "It has no tools, loads no settings, plugins, hooks or project files" [V code: `README.md:56`].
- **What the docs say.** `--tools` "doesn't affect MCP tools; to deny those too, use `--disallowedTools "mcp__*"`" [V doc: cli-reference]. `--strict-mcp-config` skips the servers in `.mcp.json`, `~/.claude.json` and plugins [V doc: cli-reference]. User-scope MCP servers live in `~/.claude.json` [V doc: mcp], which is not a settings file [I], so `--setting-sources ""` likely still loads them. `claude -p` without `--bare` loads what an interactive session would, "including anything configured in the working directory or `~/.claude`" [V doc: headless]. `claude -p` starts in Manual (`default`) mode [V doc: permission-modes], where a tool call that needs approval is denied [V doc: headless].
- **Attacker and path in.** Text pasted into the person's own message (a log, a web snippet) reaches the judge redacted [V code: `judge.py:89-113`].
- **What could go wrong.** Each typed message may start the person's user-scope MCP servers (processes, network connections), and their tools are offered to the judge. Calls are most likely denied in Manual mode [I]. Mostly a cost and an inaccurate README claim.
- **Current defence.** `--setting-sources ""`, `--tools ""`, `ENABLE_CLAUDEAI_MCP_SERVERS=false`, temp folder as working directory, `NSIT_JUDGING=1` [V code: `judge.py:167-182`].
- **Existing tests.** `test_background_judge: TheDefaultJudge.test_it_asks_haiku_headless_with_nothing_loaded` checks argv. Its comment "no tools: it can only answer" [V code: `tests/test_background_judge.py:325`] is not quite what the docs say.
- **Proposed tests.** Fake `claude` on `PATH`, as `TheDefaultJudge` does: argv contains `--strict-mcp-config` (with no `--mcp-config`) and `--disallowedTools` `mcp__*`. Optionally one live probe, by hand, with `--output-format json`, to read which MCP servers `system/init` lists [V doc: headless, "system/init"].
- **Edge cases.** A user-scope MCP server that fails to start (must not delay or break the judge); a project-scope `.mcp.json` (not loaded: the judge runs in the temp folder).
- **Realism.** Low.
- **Open questions for the grilling.**
  1. Add `--strict-mcp-config` and `--disallowedTools "mcp__*"`, or try `--bare` (which also skips hooks, skills, `CLAUDE.md` and auto memory [V doc: cli-reference])? Does `--bare` keep the person's login, or does it need an API key? [I]: needs a live check.
  2. Fix the README sentence either way?

### S11. Repo content stays data: guards for what is already defended

**Already defended. Cheap regression tests.**

- **What holds today.**
  - The hook and the CLI are run as scripts, so Python puts the script's own folder first on `sys.path`, not the working folder [V doc: Python `sys.path`; V code: `dispatch.py:10`, `bin/nsit:7`]. A `json.py` in the project root is not imported.
  - The judge's helper runs with `-I` [V code: `judge.py:106`; V doc: Python command line, `-I`].
  - Every git call is a list of arguments, with no shell [V doc: Python `subprocess`, "Security Considerations"]. Paths come after `--` [V code: `stale.py:98`; V doc: gitcli]. Branch names never reach git [V code: `ending.py:178-191`].
- **Small gaps found on the way.**
  - `until.path` is checked to be inside the project only when `nsit add` takes it [V code: `lesson.py:298-300`]. On disk, `met()` joins it to the root as is [V code: `ending.py:65-70`], so a hand-written `"/etc/passwd"` or `"../x"` is probed and can end the lesson.
  - Git pathspec magic (`:!x`, `:(top)`) in an anchor is read as magic, not literally [V doc: git, `--literal-pathspecs`]. It can only mark a lesson stale by mistake.
- **Proposed tests.**
  1. A `json.py`, `re.py` and `nsit/__init__.py` that would write a marker file, planted in the project root and in a subfolder used as `cwd`. Run every hook and every CLI command. No marker appears.
  2. Anchors and scope paths shaped like options (`--output=x`, `-c`) or pathspec magic: no file is written and the lesson isn't marked stale.
  3. `until.path` absolute, or with `..`, in a hand-edited lesson: not looked up outside the project.
- **Edge cases.** `PYTHONPATH` or `PYTHONSAFEPATH` in the environment (out of scope: that is the person's own environment, or a project's settings `env`, which can run hooks anyway).
- **Realism.** Low today. The tests keep it that way.
- **Open questions for the grilling.**
  1. Worth the suite time, or fold into S1's test class?
  2. Pass `--literal-pathspecs` (or `GIT_LITERAL_PATHSPECS=1`) on every git call?

---

## 4. Considered and dropped

- **`NSIT_JUDGE`, `PYTHONPATH` or `PATH` set by a project's `.claude/settings.json` `env`.** A project's `env` block runs under the same trust as its hooks, which can run anything [V doc: permissions, "What runs before you trust a folder"]. Nothing new for nsit to defend.
- **A hostile `.git/config` (`core.fsmonitor`, a filter driver).** A clone doesn't carry `$GIT_DIR` config or hooks; a filter only names a driver "specified in the configuration" [V doc: gitattributes; githooks]. A folder that ships its own `.git/` already runs code through Claude Code's own `git status` and the person's shell prompt [I].
- **Races on `.state/` files (swap a file between two syscalls).** Needs someone who already runs code as the person.
- **`nsit` resolved through `PATH` to something else.** Needs a writable or relative `PATH` entry; the plugin also puts its own `bin/` first [V code: `hooks.py:472-484`].
- **Prompt injection of the judge to force `LESSON` or `RETURNING`.** Its input is the person's own message. The worst case is one send-back that Claude can skip. The answer is parsed strictly [V code: `judge.py:152-164`] and tested (`test_background_judge: Verdicts.test_no_verdict_when_the_judge_fails_or_answers_nonsense`).
- **Committed lesson text as instructions to Claude.** By design: the same trust as a committed `CLAUDE.md`. Only the hidden-character angle (S9) and the no-prompt write (S4) are kept.
- **Git argument injection.** All calls are list-form with fixed options; paths follow `--` (S11).
- **ReDoS in the line scanners and the redactor.** On a 64 KB `x/x/…@` line, `stale._paths_in`, `instructions.named_paths`, `patterns.flag` and `redact.redact` each took 0.05 s or less [V probe N]. `test_secrets: StaysFast.*` and `test_scale: AHugePrompt` already cover large prompts.
- **Circular symlinks in `.claude/rules/`.** `rglob` doesn't follow them on 3.9 or 3.14 [V probe H; V doc: Python `pathlib`].
- **A rename that rewrites a lesson's rule with words from a file name** (`stale._reworded` [V code: `stale.py:207-211`]). Needs a merged rename; visible in review; Claude sees file names anyway.
- **Secrets.** Covered by ADR 0005 and `test_secrets`. A secret sent somewhere new through a symlink is part of S1.
- **Huge prompts and payloads.** Already measured in #29, item 11.

---

## 5. Probe log

All in throwaway git projects under `$SCRATCH`, outside the repo, with `env -i PATH=… HOME=$SCRATCH/fakehome NSIT_JUDGE=off CLAUDE_PROJECT_DIR=<project> CLAUDE_PLUGIN_ROOT=solution`.

| Probe | What I did | What happened |
| :- | :- | :- |
| A | `.claude/nsit/.state -> ../../../victim` (a folder with a file and a subfolder), then a `SessionStart` (`startup`) | `victim` emptied |
| A2 | Committed `.claude/nsit/.state -> ../../..` in an origin repo (`git ls-files -s` shows `120000`), cloned it next to a `victim` folder, `SessionStart` on the clone | The clone's own files (`.git` too) and `victim` deleted; the plugin recreated `.claude/nsit/{lessons,.state,.gitignore}` and answered with the standing instruction |
| B | `log.jsonl -> ../../../fake_rc`, a lesson file with `id: "L-0001 $(touch PWNED_FROM_LOG)"` and no body, `SessionStart` | `fake_rc` got `{"time": …, "action": "render", "id": "L-0001 $(touch PWNED_FROM_LOG)"}`; `bash ./fake_rc` created `PWNED_FROM_LOG` |
| C | `.gitignore -> outside file`, `lessons/archive -> outside folder`, a lesson whose `until.date` had passed, `SessionStart` | Outside file rewritten one word per line plus the plugin's lines; ended lesson written into the outside folder |
| C2 | `lessons/L-0001-note.md.tmp -> outside file`, a lesson with `$(touch PWNED_FROM_TMP)` in its rule and no body, `SessionStart` | Outside file overwritten with the lesson text; sourcing it created `PWNED_FROM_TMP`; the lesson file became the symlink |
| F | `scope.command_matches(["(.+)+#"], "echo " + "a"*n)` and globs through `scope.path_in_scope`, each under a 12 s alarm | 18 chars 0.03 s, 20 0.12 s, 22 0.48 s, 24 1.9 s, 26 7.7 s, 40 over 12 s. Glob `**/*a…ab` (8 stars) on 40 `a`s 1.1 s |
| F2 | Glob `**/` + `*a`×12 + `b` (28 chars) on 40 and 60 `a`s; `{a,a}`×30 on 31 and 40 `a`s | Over 12 s; 10.6 s and 10.7 s |
| F3 | Block lesson `^git commit` + target `--no-verify`; `PreToolUse` for `git commit --no-verify -m "fix the login page now"`; then the same with a second block lesson holding `(.+)+#` | Deny in 0.05 s; then still running at 15 s. My wrapper's kill left the Python process running; I killed it by hand |
| H | `.claude/rules/team.md -> ../../../private_notes.txt` (two equal lines and one other); `nsit fix-instructions`. Then `.claude/rules/loop -> .` and `rglob('*.md')` on Python 3.14.6 and 3.9.6 | Two lines of the outside file printed as duplicates. `rglob` found only `team.md` on both versions |
| H2 | `.claude/rules -> ../../sibling` with 5,000 `.md` files (100,000 lines), one path lesson, `SessionStart` | 0.58 s (the scan stops at 1,000 paths) |
| I | Block lesson as in F3. `PreToolUse` for `nsit end L-0002 --because "…"`, run it, retry the commit. Then a fresh copy and `nsit add --update L-0002` with `scope.commands: ["^nothing-matches-this$"]` | `allow`; ended; the commit got no decision. `allow`; mode stayed `block`, `target` gone; the commit got no decision |
| J | 100,000-commit history via `git fast-import`. `git log -n 1 --format=%h -- docs/never-here.md`. Then a `CLAUDE.md` with 25 slash-words naming nothing, `SessionStart` | 0.38 s per call. Session start 8.1 s |
| K | `PreToolUse` for `"nsit' list '";touch PWNED_ONE_LINE #'`, then the command in `bash -c` and `zsh -c` | `allow`; both shells ran `touch` |
| K2 | `is_exact_nsit` on mismatched-quote variants; the heredoc variant in `bash -c` | All approved; bash ran `touch PWNED_HEREDOC` |
| L | Block lesson "Do not change files in src/legacy …" on `src/legacy/**`. Edit with `src/legacy -> ../lib/legacy`; Edit with a real folder; Bash `sed -i '' s/a/b/ src/legacy/x.js` | No decision; deny; no decision |
| M | Lesson with 10 tag characters in `id` and in `rule`, 10 variation selectors and U+202E in `rule`, `SessionStart` | The line kept the `id`'s tag characters and the variation selectors; the `rule`'s tag characters and U+202E were dropped |
| N | `stale._paths_in`, `instructions.named_paths`, `patterns.flag`, `redact.redact` on `"x/"*n + "@"` up to 64 KB | All 0.05 s or less |
| O | `PreToolUse` for `nsit add` with `agent_id` and no typed turn; the CLI with `"source": {"by": "the team lead", "words": "we agreed on this"}`; a new `SessionStart` | `allow`; recorded as "Said by the team lead … "we agreed on this""; shown under "Always-on lessons for this project, follow them" |
