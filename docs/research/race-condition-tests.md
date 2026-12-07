# Race-condition tests worth writing for nsit

Research date: 2026-12-07. Driver: making several Claude Code sessions in one project reliable when they add, end and change lessons. This follows #40 (one `.state/` folder per session).

Sources:

- The plugin at `main` (65cc97e): `solution/lib/nsit/store.py`, `cli.py`, `hooks.py`, `ending.py`, `ids.py`, `drafts.py`, `stale.py`, `failures.py`, `remarks.py`, `judge.py`, `solution/hooks/`, `solution/bin/nsit`. Also ADRs 0001, 0004, 0008 and 0011, `docs/research/session-env.md`, `tests/harness.py`, `tests/ACCEPTANCE.md`, and the concurrency tests that already exist (named in §4).
- The Claude Code hooks reference, https://code.claude.com/docs/en/hooks (fetched as `.md` on 2026-12-07).
- POSIX.1-2024: `rename()` at https://pubs.opengroup.org/onlinepubs/9799919799/functions/rename.html and `write()` at https://pubs.opengroup.org/onlinepubs/9799919799/functions/write.html.
- Python `os.replace` / `os.rename`: https://docs.python.org/3/library/os.html.
- macOS `flock(2)` (`man 2 flock`, Darwin 27).
- Local probes. They ran the real CLI and hook against throwaway git projects in a temp folder, with `NSIT_JUDGE=off`. Two of them wrap one plugin function to force an interleaving, the way `test_end_conditions.OneGitSnapshot` wraps `ending._git`. The scripts were not kept; §6 says what each one did.

How to read it: **[V]** means checked against the named source (`doc`, `code` = file:line at 65cc97e, `probe` = §6). **[I]** means my inference: check it before relying on it. **Confirmed** means a probe showed the damage, not just the code path.

---

## 1. Answer

The tests are ranked by likelihood × damage. R1 to R5 fail today, and every one of those failures was confirmed by a probe. R6 and R7 are guards, expected to pass.

| # | Test | Realism | Today |
| :- | :- | :- | :- |
| R1 | An ended lesson stays ended while another session counts a violation of it, updates it or repairs it | medium | **fails**: the lesson comes back active, and its archived copy gets renumbered |
| R2 | Two sessions saving a remark as a draft at once both keep it | high | **fails**: both writes get the same `D-` id, and one remark is lost (23 of 60 in a natural run) |
| R3 | Several sessions starting at once end a lesson once and sweep an idle session once | medium | **fails**: duplicate `end` log lines and duplicate drafts |
| R4 | A lesson that another session changed is shown again here | high | **fails**: the old text stays in this session's context |
| R5 | An always-on lesson recorded in another session reaches this one without a restart | high | **fails**: the main agent never sees it, though its subagents do |
| R6 | A kill at any moment leaves no torn file and no junk in the committed folder | medium | passes, except for a leftover `lessons/*.md.tmp` |
| R7 | Writes under the lock from two sessions at once are all kept (ids, violation counts, failures, remarks) | high | passes (guard) |

The common thread: the **lessons lock** (`.state/lessons.lock`) guards adding a lesson, counting a violation, the stale scan and renumbering. Ending, superseding, scrubbing and re-rendering a lesson skip it, and so does everything about drafts. Each of these is a read-modify-write of a shared file, so the unlocked ones are where the bugs are. R4 and R5 are not timing races. They are stale views that come from per-session state, and they are the most common way two sessions disagree about the lessons.

---

## 2. How the store is written today

| What | How it is written | Lock | Source |
| :- | :- | :- | :- |
| One lesson file | `_write_atomic`: writes to the fixed name `<file>.tmp`, then `os.replace` | depends on the caller (rows below) | [V code: `store.py:522-529`] |
| `nsit add` (pick the id, write the file) | inside `store.locked()` | lessons lock | [V code: `cli.py:88-130`] |
| `nsit add --supersedes` (archive the old one) | **after** the locked block | none | [V code: `cli.py:141-143`] |
| Count a violation or escalate | reads, then writes under the lock | lessons lock | [V code: `store.py:441-454`] |
| Stale scan (repair, stale, revive) | under the lock | lessons lock | [V code: `stale.py:227-250`] |
| Renumber duplicate ids | looks again under the lock | lessons lock | [V code: `ids.py:26-32`] |
| End a lesson (`nsit end`, a condition met at session start, or after a git merge) | writes the archive copy, then unlinks the active one | **none** | [V code: `store.py:364-380`, `cli.py:373`, `ending.py:36-56`, `hooks.py:98`, `hooks.py:397`] |
| Scrub a secret, re-render a body | `write_lesson` | **none** | [V code: `store.py:407-431`, called at `hooks.py:100-106`] |
| Next lesson id | the highest `L-*.md` anywhere under the store, plus one | run under the lessons lock by `nsit add` | [V code: `store.py:352-358`] |
| Draft id and file | the highest `D-` id plus one, then `D-n.md.tmp` and `replace` | **none** | [V code: `drafts.py:60`, `96-112`] |
| `log.jsonl` | `open(..., "a")`, one `write` per line | none needed (O_APPEND) | [V code: `store.py:481-486`] |
| `failures.json`, `remarks.json`, `skipped.jsonl` | read-modify-write under their own lock | own lock | [V code: `failures.py:94-110`, `remarks.py:89`, `store.py:244`] |
| `shown.json` (per session) | under `shown.lock` in the session folder | own lock | [V code: `store.py:264-286`] |
| Judge verdict (per session) | a temp name unique to the pid, then `replace`; no `mkdir` | none needed | [V code: `judge.py:207-211`] |
| `.gitignore`, `.gitattributes` | `write_text` in place, only when lines are missing | none | [V code: `store.py:161-174`] |

`_locked` is `fcntl.flock(LOCK_EX)` with no timeout. If the lock file can't be opened or `flock` fails, it **runs the block without a lock** [V code: `store.py:489-503`].

---

## 3. Platform facts that matter

- **Hooks run concurrently.** "When an event fires, its matching hooks run in parallel" [V doc: hooks, "Hook handler fields"]. "`PostToolUse` fires once per tool, which means it fires concurrently when Claude makes parallel tool calls" [V doc: hooks, PostToolBatch]. Each session is its own Claude Code process, and nothing in the docs serialises hooks across sessions [I]. Subagents run in parallel inside a session, and the judge is a detached process (ADR 0004) [V code: `judge.py:108-110`].
- **Hooks get cancelled.** A command hook that reaches its `timeout` is cancelled and its output discarded [V doc: hooks, "Timeouts"]. The docs don't name the signal, so the tests should assume SIGKILL. nsit gives every hook 10 s [V code: `hooks.json`]. SessionEnd hooks share a 1.5 s budget, and "Timeouts set on plugin-provided hooks don't raise the budget" [V doc: hooks, "SessionEnd"]. So nsit's SessionEnd (flush a draft, then `rmtree`) gets 1.5 s, not 10.
- **`rename` is atomic for readers.** "If the directory entry named by new exists, it shall be removed and old renamed to new … a directory entry named new shall remain visible to other threads throughout the renaming operation and refer either to the file referred to by new or old" [V doc: POSIX rename]. `os.replace`: "If successful, the renaming will be an atomic operation (this is a POSIX requirement)" [V doc: Python os].
- **But a shared temp name is not.** Two writers that both use `<file>.tmp` truncate each other's temp file. The first `replace` can then move a half-written inode into place, and the second `replace` fails with ENOENT [I, from `store.py:523` and `drafts.py:110`]. The judge already avoids this with a temp name unique to the pid [V code: `judge.py:209`].
- **O_APPEND.** "The file offset shall be set to the end of the file prior to each write and no intervening file modification operation shall occur between changing the file offset and the write operation" [V doc: POSIX write]. A log line goes out in one `write` call, so lines from different sessions don't interleave [I]. No torn line was seen in the kill probe [V probe P5].
- **`flock` is advisory.** "Processes may still access files without using advisory locks" [V doc: flock(2)]. That is exactly the gap in R1: the ending path never asks for the lock. The OS drops the lock when its holder exits, so a killed holder never leaves it stuck [I, standard flock semantics; the man page doesn't say].

---

## 4. Tests

All of them fit the existing style, `PluginTest` and `Session` from `tests/harness.py`. They can go in a new `tests/test_sessions_race.py`, or the cross-session ones can extend `test_edge_cases.TwoSessionsInOneProject`. Two ways to set up the race:

- **Natural:** start N `Popen`s first, then write each one's stdin, as `test_unique_ids.test_two_nsit_add_runs_at_the_same_moment_get_different_ids` does.
- **Forced:** run `hooks.main` or `cli.main` in a subprocess with one function wrapped, so that it runs the competing command at the exact moment. This is the `GIT_COUNTER` pattern in `test_end_conditions.py`, and the harness allows it: "A few tests do import one, in a subprocess of their own" [V code: `harness.py:7-9`]. The forced version is deterministic. Use it for the assertion, and the natural one as a smoke run.

A test that fails today goes in as `@unittest.expectedFailure` until it is fixed, per `tests/ACCEPTANCE.md` ("Known gaps"). `./check` does not run the tests: run them with `cd tests && python3 -m unittest discover -s . -p 'test_*.py'` [V code: `tests/ACCEPTANCE.md:5`].

### R1. An ended lesson stays ended

**Confirmed.**

- **Scenario.** Session A runs `git merge feature/redesign`. Its PostToolUse ends L-0001 (`until: branch_merged`) [V code: `hooks.py:396-397`]. At the same moment, session B's PostToolUse counts an edit under `src/legacy/**` against L-0001. Variants: the person runs `nsit end L-0001` in a terminal while B escalates it; `nsit add --update L-0001` or the stale scan runs in B while A ends it; A runs `nsit add --supersedes L-0001` while B runs `--update L-0001`. Superseding archives the copy A read before B's update, so B's update is lost [I, `cli.py:141-143`].
- **Why it fails.** `record_violation` reads the lesson and writes it back under the lessons lock [V code: `store.py:441-454`]. `end_lesson` takes no lock: it writes the archive copy and unlinks the active file [V code: `store.py:369-375`]. The write lands after the unlink and recreates the active file.
- **Seen.** The active file came back `status: "active"`, `violations: 1`, with the archived copy next to it. At the next session start the renumber kept the active one as L-0001 and renamed the **archived** one to L-0002 [V probe P1]. So the person's "end" is quietly undone and a gate or block lesson is back in force.
- **Assert.** After both runs: no lesson id has both an active file and an archived one. The ended lesson is in `archive/` only. `nsit list` shows it under Ended. The next session start renumbers nothing.
- **Provoke.** Forced: a wrapper entry point that wraps `nsit.lesson.hardest_mode` (called between the read and the write, `store.py:449`) to run `nsit end L-0001 --because …` as a subprocess, then calls `store.Store(root, "B").record_violation(...)` or `hooks.main` with a PostToolUse Edit payload. Parametrise it over the variants above.
- **Fix hint.** Run `end_lesson`, `supersede_lesson`, `scrub` and `rerender` under `store.locked()`, and re-read the lesson by id inside the lock. Give `_write_atomic` a unique temp name.

### R2. Two sessions saving a remark as a draft at once both keep it

**Confirmed.**

- **Scenario.** Two terminals, and in each one the person said something lesson-like that wasn't recorded. Both type their next message at about the same time. Each UserPromptSubmit first saves the previous turn as a draft [V code: `hooks.py:212`]. The same happens at SessionEnd, PreCompact and Stop [V code: `hooks.py:142`, `314`, `276`].
- **Why it fails.** `drafts._next_id` reads the folder with no lock, and `_write` replaces `D-n.md` blindly [V code: `drafts.py:96-112`]. Both sessions pick `D-0001`, and the second write overwrites the first. The log still shows two `draft` lines for `D-0001`.
- **Seen.** Forced: one draft was left, holding A's words, and B's "never push to main directly" was gone [V probe P2]. Natural, with 6 sessions at once over 10 rounds: 23 of 60 remarks were lost [V probe P3]. This is the plugin's core promise ("never say it twice") failing silently.
- **Assert.** Every pending remark ends up in its own draft file. Draft ids are unique, and there are as many `draft` log lines as draft files. Also: `nsit discard D-n` or `from_draft` run in two sessions at once never shows a traceback (`path.unlink()` has no `missing_ok`) [V code: `drafts.py:92`].
- **Provoke.** Natural: N sessions, each with a flagged turn (a "from now on …" message, judge off), send their next message through N `Popen`s at once. Forced: wrap `drafts._write` to run session B's UserPromptSubmit hook first.
- **Fix hint.** Pick the id and write the file under a drafts lock, or create the file with `O_CREAT|O_EXCL` and retry on the next id.

### R3. Several sessions starting at once end a lesson once and sweep an idle session once

**Confirmed.**

- **Scenario.** Starts often come together: tmux or the IDE restoring windows, a script that fans out `claude -p` runs, or two terminals opened the morning a `date` lesson expires. Each session start runs `ending.check` with no lock [V code: `hooks.py:98`, `ending.py:36-56`]. Each one also sweeps the other sessions' folders that have sat idle for a day, saving their pending remark as a draft first [V code: `hooks.py:146-158`].
- **Seen.** 4 starts at once, 10 rounds: 23 `end` log lines where 10 were expected, and 16 drafts of the one idle remark where 10 were expected [V probe P4]. Every session also reports "ended" to its Claude. `log.jsonl` is committed, so the extra lines show up in history.
- **Assert.** Exactly one `end` line per lesson that ended. Exactly one draft per swept session's remark. Exactly one session's start reports the ending (or all of them do, but the log holds one line: pick one and test it).
- **Provoke.** Natural: one `nsit add` with `until: {"kind":"date","date":"2026-12-05"}` and `NSIT_NOW` set before that day. Then one idle session with a flagged turn, its folder `os.utime`d 25 h back (as `test_a_session_gone_for_a_day_is_swept…` does). Then N SessionStart `Popen`s with a later `NSIT_NOW`.
- **Fix hint.** `end_lesson` under the lock, re-checking that the file still exists (the R1 fix covers this). The sweep claims a folder with an atomic `rename` to `.state/<id>.sweeping` before it flushes, so only one sweeper wins.

### R4. A lesson that another session changed is shown again here

**Confirmed.** This is not a timing race: it is a stale per-session view.

- **Scenario.** Session A reads `src/billing/fees.js` and is shown L-0001 "use npm scripts". In session B the person corrects it, and Claude runs `nsit add --update L-0001` ("pnpm, never npm"). Back in A, Claude reads `src/billing/tax.js`.
- **Why it fails.** `shown.json` records lesson **ids** only [V code: `store.py:277-285`], so A treats the changed lesson as already shown. The gate doesn't refuse either, for the same reason [V code: `hooks.py:503`].
- **Seen.** After B's update, A's next read in scope said nothing [V probe P6].
- **Assert.** After an update, a supersede or an escalation in another session, A's next action in the lesson's scope shows the new text once.
- **Provoke.** Sequential, no timing needed: two `Session`s with their own env files.
- **Fix hint.** Key the shown record by id plus a hash of the rule, mode and scope.

### R5. An always-on lesson recorded in another session reaches this one

**Confirmed.** Not a timing race either.

- **Scenario.** B records "Always answer in British English" (`scope: {always: true}`). A keeps working for hours.
- **Why it fails.** Always-on lessons are shown only at SessionStart and SubagentStart [V code: `hooks.py:107-109`, `166-182`]. UserPromptSubmit brings up only lessons with a task scope [V code: `hooks.py:225-226`].
- **Seen.** A's next message, read and edit showed nothing. A's new subagent did get the lesson [V probe P6]. So A's subagents follow a rule its main agent was never told.
- **Assert.** A's next UserPromptSubmit, or its next tool call, shows an always-on lesson that was added, updated or escalated elsewhere since A last saw the list, once.
- **Provoke.** Sequential, two `Session`s.
- **Fix hint.** On UserPromptSubmit, compare the always-on ids and hashes with `shown.json` and inject the new ones.

### R6. A kill at any moment leaves no torn file and no junk in the committed folder

**Mostly passes.**

- **Scenario.** Claude Code cancels a hook at its timeout, or at the 1.5 s SessionEnd budget [V doc: hooks]. The person hits Ctrl-C on `nsit add`, or quits during a session start.
- **Seen.** 60 runs of `nsit add` and a violation-counting PostToolUse, each SIGKILLed after a random 20 to 150 ms, killed 11 of them mid-run. No lesson file was unreadable, no log line was torn, and `.gitignore` was intact. **But** `lessons/L-0012-….md.tmp` was left behind [V probe P5]. It sits in the committed `lessons/` folder, where `git add -A` would pick it up. `next_id` ignores it, so the next lesson reuses L-0012 under another slug, and the orphan stays forever [V code: `store.py:354`, `523`].
- **Assert.** After any kill: every file in `lessons/` parses (`nsit list` reports nothing unreadable), each lesson is either recorded whole and logged or absent, no `*.tmp` is left under `lessons/` (or `.tmp` is gitignored and swept), and every line of `log.jsonl` parses.
- **Provoke.** A loop of `Popen` plus `send_signal(SIGKILL)` after `random.uniform(0.02, 0.15)` s. Seed the RNG and run 50 or more iterations.
- **Fix hint.** Give temp files a unique name in `.state/`, which is gitignored, or sweep stale `*.tmp` files at session start.

### R7. Writes under the lock from two sessions at once are all kept

**Expected to pass.** This one is a guard, so the R1 to R3 fixes don't break the parts that work.

- **Scenario.** Session A and session B each run `nsit add` (with their own `NSIT_SESSION`) while subagents in both trip violations of the same lesson and fail Bash commands.
- **Assert.** All lesson ids are unique, and each lesson carries its own session's id and words. The violation count equals the number of violating edits, and the escalation is logged once. Failure ids (`F-`) and remark ids (`R-`) are unique.
- **What exists.** Parallel `nsit add` with no session [V code: `test_unique_ids.py:134-147`]. Two parallel violations in one session [V code: `test_escalate_and_block.py:153-157`]. Parallel gate and parallel reads in one session (`test_gate.py:111`, `test_scoped_injection.py:260`). Not yet covered: the same runs from **two sessions**, each sourcing its own env file, mixed in one burst.
- **Provoke.** Natural: 2 sessions × 4 `Popen`s each (adds, post-edits, failed Bash).

---

## 5. Considered and dropped

- **Torn `log.jsonl` lines.** One `write` per line with O_APPEND [V doc: POSIX write], and none was seen under SIGKILL [V probe P5]. R6 already asserts it.
- **The judge writing into a session folder that is gone.** `_write` has no `mkdir` and uses a temp name unique to the pid, so it fails quietly [V code: `judge.py:207-211`].
- **`nsit add` without `NSIT_SESSION` takes the newest session's turn.** That is the documented fallback for the person's own terminal [V code: `cli.py:51-53`; `docs/research/session-env.md`, "When it is missing"]. It is a design choice, not a race: test it only if the fallback changes.
- **Lock waits past the 10 s hook timeout.** PreToolUse (block and gate) never takes the lessons lock [V code: `hooks.py:431-506`], so enforcement can't stall. A PostToolUse killed while it waits loses one violation count at most.
- **The lock silently off where `flock` fails** (some network filesystems) [V code: `store.py:492-502`]. It is real, but no test in a temp folder can reach it. Document it in the README instead.
- **Two sessions writing `.gitignore` on first use.** They write the same content, and it happens only once [V code: `store.py:165-168`].

---

## 6. Probe log

All on macOS (Darwin 27), with `python3` from PATH and `NSIT_JUDGE=off`, in fresh `git init` folders under the system temp folder.

- **P1 (R1).** `nsit add` a path-scoped lesson. Wrap `nsit.lesson.hardest_mode` to run `nsit end L-0001 --because …` as a subprocess, then call `Store(root, "sess-b").record_violation("L-0001", "edit", …)`. Result: the active file came back (`status: "active"`, `violations: 1`), with the archived copy next to it. One SessionStart later, the archived copy was renamed `L-0002-…`.
- **P2 (R2, forced).** Sessions A and B each start and say a "from now on …" message. Wrap `drafts._write` to run B's next UserPromptSubmit hook first, then call `drafts.flush(Store(root, "A"))`. Result: one file, `D-0001.md`, with A's words. The log has two `draft` lines for `D-0001`.
- **P3 (R2, natural).** 6 sessions, each with a flagged turn, send their next message through 6 `Popen`s at once. 10 rounds: 23 of 60 remarks lost.
- **P4 (R3).** One lesson with `until` date 2026-12-05, added at `NSIT_NOW=2026-12-01`. One idle session with a flagged turn, folder aged 25 h. Then 4 SessionStarts at once with `NSIT_NOW=2026-12-06`. 10 rounds: 23 `end` lines (10 expected), 16 drafts (10 expected), and never active and archived at once.
- **P5 (R6).** 60 alternating runs of `nsit add --distinct` and a PostToolUse Edit in a frozen scope, each SIGKILLed after 20 to 150 ms (11 killed mid-run). Then `nsit list`, a parse of every log line, and a check of `.gitignore`. Only damage: one `lessons/L-0012-rule-23-for-dir23.md.tmp` left behind.
- **P6 (R4, R5).** Harness `Session`s A and B. A adds a `src/billing/**` lesson and reads it. B runs `nsit add --update L-0001` with a new rule: A's next read in scope says nothing. B adds an always-on lesson: A's next message, read and edit show nothing, and A's new subagent does get it.
