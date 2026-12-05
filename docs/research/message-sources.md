# Where a message came from: what a plugin can see

Research date: 2026-12-05. Driver: issue #16 (the `UserPromptSubmit` hook must learn only from messages the person typed).

Sources:

- The official docs at code.claude.com, fetched as raw `.md` on 2026-12-05. They describe Claude Code 2.1.337, the latest on npm.
- The installed Claude Code 2.1.319 binary (`/usr/local/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe`), read as a `strings -n 8` dump. For one question I also read the 2.1.337 macOS arm64 binary from npm.
- Three live probe runs, all `claude -p` on 2.1.319, in throwaway projects outside the repo. One is from earlier today; this note added two, for $0.16 in total. Code: `verifier/probes/prompt-origin/` and `verifier/probes/prompt-origin-sources/`. Raw output: `verifier/runs/` (gitignored).
- The maintainer's own transcripts under `~/.claude/projects/...`, for shapes only: key names, enum values and counts. No message text is copied here.
- GitHub issues in `anthropics/claude-code`. These are secondary and only used to back up a finding.

How to read this document:

- **[V]** means checked against the primary source named next to it: `doc` (a docs page), `bin` (binary strings), `probe` (a run in `verifier/runs/`), `tally` (transcript shapes).
- **[I]** means my inference. Check it before relying on it.
- **issue** marks a GitHub issue. It backs up a claim but doesn't prove it.

---

## 1. Answer

1. **A command hook gets no origin signal at `UserPromptSubmit`.** The payload keys are the same for a typed prompt, a background task's report, a slash command, an SDK message marked as human, and a cron fire. The hook's environment variables are the same too. Only the prompt text differs. [V probe, doc]
2. **Claude Code knows the source before the hook runs, but drops it.** It computes a `source` value (`user`, `sdk`, `system`, `loop_wakeup`, `schedule_wakeup`) and passes it to the code that runs the hook. That code leaves the value out of the payload. The hook input schema says "Payloads may omit it while the field rolls out". 2.1.337 still leaves it out. [V bin]
3. **A mod can see the source, and can pass it on to the Python hook.** A mod is a plugin with a JavaScript module. Its `prompt.submit` handler gets `e.origin.kind`: `composer` (typed in the composer), `sdk`, `task-notification`, `scheduled-trigger`, `peer`, and others. If the mod calls `$.env.set` before `next(e)`, the Python `UserPromptSubmit` hook for that same prompt sees the variable. This is deterministic at `UserPromptSubmit`. The catch: `e.origin` on `prompt.submit` is not on any docs page I read. [V probe `probe-prompt-origin-sources-2`, bin; `$.env.set` is doc]
4. **Without a mod, the text is the only signal at `UserPromptSubmit`.** Task notifications, peer messages and auto-continuations start with fixed wrappers. A scheduled run has no wrapper, but its text exactly equals a `session_crons[].prompt` from an earlier `Stop` payload. [V probe, bin; `session_crons` is doc]
5. **By `Stop`, the transcript says where the message came from.** The user entry whose `promptId` equals the hook's `prompt_id` is written by then. It carries `origin`, `turnOrigin`, `isMeta`, `promptSource` and, for scheduled runs, `wakeupSource`. These fields are undocumented, but they match the Agent SDK's documented `SDKMessageOrigin`. [V probe, tally, doc]
6. **A foreground subagent never reaches `UserPromptSubmit`.** Its prompt and its result stay inside the parent's turn. [V probe]

---

## 2. Table

`UPS` means `UserPromptSubmit`. "Mod" means a mod's `prompt.submit` handler, which runs at the same moment, just before the settings hooks. The transcript column describes the user entry whose `promptId` equals the hook's `prompt_id`. That entry is **not** written yet at `UPS`, but it is there by `Stop` [V probe, all three runs].

| Source | Fires `UPS`? | At `UPS`: payload / env / text | Mod `e.origin.kind` | At `Stop` (payload) | Transcript entry (readable by `Stop`) | How documented |
| :- | :- | :- | :- | :- | :- | :- |
| Typed in the terminal | Yes [V doc] | Nothing in payload or env. Free text [V bin: same builder for every source; issue #94675] | `composer` [V bin; probe got `composer` for an SDK message marked human] | Nothing | `origin.kind: human`, `turnOrigin: human`, `promptSource: typed` [V tally] | `human` is documented in the SDK. The transcript fields are undocumented but observed |
| Typed while Claude works, or a prompt suggestion the person accepted | Yes, at pickup [V doc: SDK `user_message_uuids`] | Nothing. Free text. An accepted suggestion is model-written text the person chose | `composer` [I bin] | Nothing | `origin.kind: human`, `promptSource: queued` or `suggestion_accepted` [V tally] | Undocumented but observed |
| `claude -p "…"` or an SDK message without `origin` | Yes [V probe] | Nothing. `CLAUDE_CODE_ENTRYPOINT=sdk-cli`, but that is per session [V probe] | `sdk` [V probe] | Nothing | No `origin`, `turnOrigin: sdk`, `promptSource: sdk` [V probe, tally] | Undocumented but observed |
| SDK message sent with `origin: {kind: "human"}` | Yes [V probe] | Nothing [V probe] | `composer` [V probe] | Nothing | `origin.kind: human`, `turnOrigin: human`, `promptSource: sdk` [V probe] | Documented (SDK) |
| Slash command or skill the person typed | Yes. `prompt` is the line as typed, `/name args` [V doc, probe] | Nothing in payload. Then `UserPromptExpansion` fires with `expansion_type`, `command_name`, `command_args`, `command_source` [V doc, probe] | Same kind as a typed prompt, plus `e.command: {name, args}` [V probe] | Nothing | The entry is `<command-message>…` with the typed prompt's `turnOrigin`. The skill body follows as an `isMeta: true` entry [V probe, tally] | Documented |
| Foreground subagent: its prompt and its result | No [V probe] | `SubagentStart` / `SubagentStop` carry `agent_id`, `agent_type` [V doc, probe] | Not raised [V probe] | Parent `Stop` as usual | The result is a `tool_result` in the parent. The subagent's own transcript is in `subagents/`, with `isSidechain: true` [V tally] | Documented |
| Background subagent reporting back | Yes [V doc, probe] | Nothing in payload or env. Text starts `<task-notification>\n<task-id>` [V probe] | `task-notification` [V bin; probe saw this for a background Bash task] | The task was in `background_tasks` while it ran [V doc, probe] | `origin: {kind: task-notification, producer: session-task, runId}`, `turnOrigin: task_notification`, `promptSource: system`, no `isMeta` [V probe, tally] | That `UPS` fires is documented. The SDK `origin` is documented. Text and transcript are undocumented |
| Background Bash, Monitor or MCP task finishing | Yes [V probe for Bash] | Same as above [V probe] | `task-notification` [V probe] | Same as above | Same as above [V probe] | Same as above |
| Subagent hand-back (a subagent with the `SubagentHandback` tool) | Probably, when it starts a turn [I] | Transcript text starts `Another Claude session sent a message:`, then `<agent-message from=…>` and a `[Subagent hand-back]` frame [V bin, tally]. One issue comment says the hook sees `<agent-message from="…">` [issue #94675] | `peer` [I bin] | Nothing | `origin: {kind: peer, from, name, senderTaskId, handback: true}`, `turnOrigin: peer`, `promptSource: system`, `isMeta: true` [V tally] | Undocumented |
| Another session's message (`SendMessage`), or a teammate writing to the lead | Yes [V doc] | Nothing in payload. Text starts `Another Claude session sent a message:`, `… while you were working:` or `A peer session sent a message while you were working:`. The body sits in `<cross-session-message from=… from-name=…>` [V bin] | `peer` [I bin]. A mod's `session.receive` gets `e.origin.kind` too [V doc] | Nothing | `origin.kind: peer`, `turnOrigin: peer`, `promptSource: system`, `isMeta: true` [V tally] | That `UPS` fires and the SDK `peer` origin are documented. The text is undocumented |
| Channel message (MCP channel) | Probably [I] | Text `<channel source="…">` [V bin] | `channel` [V bin] | Nothing | `origin.kind: channel` [I, SDK doc] | SDK origin documented |
| Local scheduled task: `CronCreate`, `/loop 5m …`, a reminder | Yes [V doc, probe] | Nothing in payload or env. Text is the stored prompt, word for word, with no wrapper [V probe] | `scheduled-trigger`, and `e.isMeta: true` [V probe] | An earlier `Stop` listed the same text in `session_crons[].prompt` (capped at 1000 characters). A one-shot is gone from it after it fires [V doc, probe] | No `origin`, `isMeta: true`, `turnOrigin: scheduled`, `promptSource: system`, `wakeupSource: schedule_wakeup` [V probe] | That `UPS` fires and `session_crons` are documented. The rest is undocumented |
| Self-paced or bare `/loop` (`ScheduleWakeup`, `loop.md`) | Yes [V doc] | Text is the loop prompt, or the expanded `loop.md` or built-in prompt [V bin]. For the default prompt, `session_crons` shows `/loop` or `/loop (loop.md)`, so the text match fails [V bin, I] | `scheduled-trigger` [V bin] | `session_crons` lists the wakeup [V doc] | `wakeupSource: loop_wakeup`, `turnOrigin: scheduled` [V bin, I] | Same as above |
| Cloud scheduled task, Desktop scheduled task, or an SDK-declared scheduled run | Probably [I] | Cloud runs are framed as the session's assigned task [V doc] | `scheduled-trigger` [V bin] | Unknown | Cloud and SDK-declared: `origin: {kind: task-notification, subkind: scheduled-trigger}` [V doc]. Desktop: unknown | Cloud and SDK: documented. Desktop: unknown |
| Auto-continuation after a usage limit | Yes [V doc: a `UPS` hook that blocks the continuation prompt ends the wait] | Text starts `Your claude.ai usage limit has reset.` or `Your claude.ai usage is available again` [V bin, tally]. A `Notification` hook with `notification_type: quota_auto_resume_fired` fires first [V doc] | `auto-continuation` [V bin] | Nothing | `origin.kind: auto-continuation`, `turnOrigin: auto_continuation`, `promptSource: system`, `isMeta: true` [V tally] | That `UPS` fires and the notification type are documented. The text is undocumented |
| Compaction continuation | No, the summary is not a submitted prompt [I] | `SessionStart` with `source: compact`, plus `PreCompact` and `PostCompact` [V doc] | — | — | `isCompactSummary: true`, `isVisibleInTranscriptOnly: true`. Text starts `This session is being continued from a previous conversation` [V tally] | Hook side documented. Transcript undocumented |
| Text a hook adds (`additionalContext`, a `Stop` block reason) | No [I] | A system reminder, with no transcript entry. A `Stop` block keeps the same turn going with `stop_hook_active: true` [V doc] | — | `stop_hook_active` [V doc] | None [V doc] | Documented |
| A hook or Bash command posting to its own inbox socket | As a peer message [V doc: "own-child messages"] | Same as the peer row | `peer` [I] | Nothing | Same as the peer row [I] | Documented |
| A mod submitting a prompt (`$.prompt.submit`) | Probably [I] | Unknown | `plugin`, with `name` and `asUser` [V bin] | Nothing | `origin.kind: plugin` [I] | Partly documented (mods) |
| Other kinds in the binary: `coordinator`, `observer-activity`, `voice-call`, `slack-ping`, `unclassified`, artifact auto-react, `/goal` check-ins, resume of an interrupted turn | Unknown | `observer-activity` text starts `Activity was observed in the bound conversation` [V bin] | Its own kind, or `unclassified` [V bin] | Unknown | `coordinator` seen 4 times, in subagent files [V tally] | Unknown |

---

## 3. Evidence

### Docs

- **E1. `UPS` fires for more than typed prompts.** It also fires for a session-scoped scheduled task (including a `/loop` iteration), a background subagent reporting back, a message from another session, and, before v2.1.328, Code Mode output. ([hooks: UserPromptSubmit](https://code.claude.com/docs/en/hooks#userpromptsubmit)) [V doc]
- **E2. No documented input field marks a prompt's origin.** The `UPS` input is the common fields plus `prompt` and, with a custom title, `session_title`. A typed slash command arrives as typed; `UserPromptExpansion` covers the expansion. `agent_id` and `agent_type` only say which agent a hook fired in. ([hooks: Common input fields; UserPromptSubmit input; UserPromptExpansion](https://code.claude.com/docs/en/hooks#common-input-fields)) [V doc]
- **E3. The only documented "who invoked it" field on a hook is elsewhere.** `PreSkillShellCommand` has `invoked_by`: `user`, `claude` (which includes a scheduled task), or `other`. It only covers shell commands that a skill injects. ([hooks: PreSkillShellCommand input](https://code.claude.com/docs/en/hooks#preskillshellcommand-input)) [V doc]
- **E4. The `Stop` payload documents `background_tasks` and `session_crons`.** `session_crons[].prompt` is "Prompt submitted when the cron fires", capped at 1000 characters. Entries come from `CronCreate`, `ScheduleWakeup` and `/loop`. ([hooks: Stop input](https://code.claude.com/docs/en/hooks#stop-input)) [V doc]
- **E5. Auto-continuation has a documented notification.** `Notification` with `quota_auto_resume_fired` fires when Claude Code continues after a usage limit (v2.1.234+). A `UPS` hook that blocks the continuation prompt ends the wait, so `UPS` does see that prompt. ([hooks: Notification](https://code.claude.com/docs/en/hooks#notification); [interactive mode: wait for a usage limit to reset](https://code.claude.com/docs/en/interactive-mode)) [V doc]
- **E6. The Agent SDK documents message origins, but only on its message stream.** `SDKMessageOrigin` has the kinds `human`, `channel`, `peer`, `task-notification` (with `subkind` `scheduled-trigger`, `peer-send-message` or `external-event`), `coordinator`, `auto-continuation` and `unclassified`. `SDKResultMessage.origin` holds the origin of the message that started the turn. The docs say: "To detect a task-notification turn, check `origin.kind === "task-notification"` … rather than matching on the notice text." ([Agent SDK TypeScript: SDKMessageOrigin, SDKResultMessage, SDKTaskNotificationMessage](https://code.claude.com/docs/en/agent-sdk/typescript#sdkmessageorigin)) [V doc]
- **E7. Mods are plugins, and they run in `claude -p`.** `hooks/hooks.json` names the module under `modules` and can also hold settings hooks. Mods need v2.1.287+. `disableAllHooks`, `--safe-mode` and the organization setting `allowManagedModsOnly` stop them. `$.env.set` "Sets an environment variable for Claude Code and for commands and MCP servers it starts afterward". `session.receive` gives `e.origin.kind` for messages that arrive. ([mods overview: Where mods run, Turn mods on or off](https://code.claude.com/docs/en/plugins/mods/overview); [mods reference: Files](https://code.claude.com/docs/en/plugins/mods/reference#files); [mods admin](https://code.claude.com/docs/en/plugins/mods/admin); [mods API: session.receive](https://code.claude.com/docs/en/plugins/mods/api)) [V doc]
- **E8. A hook can post into its own session.** A hook or Bash command can post to the session's inbox socket. Claude Code delivers that "own-child" message like a peer message. Claude Code also tells the receiving Claude that a peer message is not from the user. ([cross-session messaging: The session's inbox socket; How a session treats an incoming message](https://code.claude.com/docs/en/cross-session-messaging)) [V doc]
- **E9. Changelog entries.** 2.1.183: "scheduled task and webhook trigger deliveries … now classify as task notifications". 2.1.205: notifications "explicitly state that no human input has occurred". 2.1.299: `UPS` runs before a skill or custom slash command expands. 2.1.333: mods get `next.origin.isByPerson`. ([changelog](https://code.claude.com/docs/en/changelog)) [V doc]

### Binary

These come from 2.1.319 strings unless noted. Excerpts are cut short.

- **E10. The `UPS` hook input schema declares a `source` field.** `source:B(["user","sdk","system","loop_wakeup","schedule_wakeup","poll_event"]).optional().describe("Who authored/injected the prompt: `user` = submitted from the interactive composer, `sdk` = non-interactive entrypoint (`-p` / Agent SDK), `loop_wakeup` = dynamic /loop wakeup, `schedule_wakeup` = scheduled-task fire …, `system` = other machine-injected turns (peer/channel messages, task notifications, auto-continuation) … Payloads may omit it while the field rolls out.")` [V bin]
- **E11. The value is computed and passed in, then dropped.** The caller runs `HOt(text, mode, ctx, Scr({promptSource, wakeupSource}), …)`. `Scr` maps `typed`, `queued` and `suggestion_accepted` to `user`. It passes `sdk` and `system` through, and a wakeup source wins over both. Inside `HOt`, the hook input is `{...common, hook_event_name:"UserPromptSubmit", prompt:e, ...!1, session_title:…}`. The fourth argument is never used, and `...!1` is a spread compiled to `false`. 2.1.337 has the same `...!1`. [V bin, 2.1.319 and 2.1.337]
- **E12. The common hook fields carry no origin either.** The common builder returns `session_id, transcript_path, cwd, scratchpad_dir, prompt_id, permission_mode, agent_id, agent_type, effort`. [V bin]
- **E13. How `turnOrigin` is set.** `turnOrigin` is set after input processing, so after the hooks. The rules: any wakeup source gives `scheduled`. Origin kind `human` gives `human`. `auto-continuation` gives `auto_continuation`. `task-notification` gives `task_notification`; with subkind `scheduled-trigger` it gives `scheduled`. `peer`, `channel`, `coordinator`, `observer-activity` and `slack-ping` give `peer`. `unclassified` and `voice-call` give `host_synthetic`. `plugin` gives `system`. With no origin: `isMeta` gives `system`, `promptSource: sdk` gives `sdk`, anything else gives `unknown`. [V bin]
- **E14. A headless cron fire is queued as a plain prompt.** It is enqueued as `{mode:"prompt", value:<stored prompt>, isMeta:true, skipSlashCommands:true, modelScheduledOrigin:true, wakeupSource:"schedule_wakeup"|"loop_wakeup", …}`. No wrapper is added. A bare `/loop` resolves to `loop.md` or the built-in prompt (`resolveLoopDefaultFire`). In listings it shows as `/loop` or `/loop (loop.md)`. [V bin]
- **E15. The mod `prompt.submit` event gets an `origin`.** It is built by `eSi({origin, bridgeOrigin, wakeupSource, mode, promptSource})` (named `xld` in 2.1.337):
  - origin kind `human` gives `composer`, or `bridge` over Remote Control.
  - `plugin`, `channel`, `peer`, `coordinator`, `auto-continuation`, `observer-activity` and `slack-ping` keep their own kind.
  - `task-notification` gives its `subkind`, or `task-notification`.
  - With no origin: mode `task-notification` gives `task-notification`, and a wakeup source gives `scheduled-trigger`.
  - Also with no origin: `promptSource` `sdk` gives `sdk`, while `typed`, `queued`, `suggestion_accepted` and `system` give `unclassified`.

  The mod hooks wrap the core that runs the settings `UPS` hooks, so a mod runs first. [V bin, 2.1.319 and 2.1.337]
- **E16. Wrapper strings.** Each line below is one wrapper and what it marks.
  - Peer messages: `Another Claude session sent a message:`, `Another Claude session sent a message while you were working:`, `A peer session sent a message while you were working:`.
  - Message bodies: `<agent-message …>` and `<cross-session-message from=… from-name=…>`.
  - Hand-back reports: `[Subagent hand-back] The text below is the final report of a subagent …`.
  - Channels: `<channel source="…">`.
  - Observer activity: `Activity was observed in the bound conversation`.
  - Auto-continuation: `Your claude.ai usage limit has reset. Continue the task …` and `Your claude.ai usage is available again before the usage-limit reset. …`.

  I found no wrapper for scheduled-run text. [V bin]
- **E17. Hook processes get per-session variables only.** The environment builder for child processes sets `CLAUDECODE`, `CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_CHILD_SESSION`, `CLAUDE_CODE_SESSION_ATTENDED` (`"1"`/`"0"`), `CLAUDE_PID` and `CLAUDE_EFFORT`. None of them is per message. [V bin]
- **E18. Only internal empty dispatches skip the submit hooks.** Four enqueue sites set `skipSubmissionHooks`; all are internal empty or orphaned-permission dispatches. Peer, task-notification and cron prompts don't set it. [V bin]

### Probe runs

All runs are `claude -p` on 2.1.319, in a throwaway git project outside the repo.

- **E19. `probe-prompt-origin-1`, Opus, about $0.12.** This run is from earlier today and is not part of this note's spend; see `verifier/probes/prompt-origin/FINDINGS.md`. A typed prompt and a background subagent's report had identical `UPS` keys. The report started `<task-notification>`. At `UPS`, the transcript had no entry for the `prompt_id`; at `Stop` it did. [V probe]
- **E20. `probe-prompt-origin-sources-1`, Sonnet, $0.082.** This run uses stream-json input. It sent three messages: one with no origin, a plugin slash command, and one with `origin: {kind: "human"}`. It also ran a foreground subagent, a background Bash task, and a `CronCreate` one-shot that fired between turns. The results:
  - Every `UPS` payload had the same 7 keys: `cwd, hook_event_name, permission_mode, prompt, prompt_id, session_id, transcript_path`.
  - All 13 hook calls had the same set of environment variable names.
  - The foreground subagent fired `SubagentStart` and `SubagentStop`, and no `UPS`.
  - The cron fire's `prompt` was the stored text, word for word. The `Stop` before it listed that text in `session_crons`. Its transcript entry had `isMeta: true`, `turnOrigin: scheduled`, `promptSource: system`, `wakeupSource: schedule_wakeup` and no `origin`. Its SDK `result` had no `origin`, but the stream had `command_lifecycle` `started` with `wakeup_source: schedule_wakeup`.
  - The slash command fired `UPS` with the typed line, then `UserPromptExpansion` with `command_source: plugin`.

  [V probe]
- **E21. `probe-prompt-origin-sources-2`, Sonnet, $0.078.** Same script, with a probe mod added to the plugin. The mod's `prompt.submit` saw `e.origin.kind` as `sdk` for the plain message, `task-notification` for the background Bash report, `sdk` with `e.command` set for the slash command, `composer` for the message marked human, and `scheduled-trigger` for the cron fire. `next.origin` was `{plugin: engine, tier: core}` every time. The mod called `$.env.set('NSIT_PROBE_ORIGIN', …)` before `next(e)`. The Python `UPS` hook then read the matching value for all 5 prompts. [V probe]

### Transcript tally (shapes only)

- **E22. What 1,001 transcript files hold.** The files are main and subagent sessions under `~/.claude/projects/...`, with 18,979 user entries, from Claude Code 2.1.183 and 2.1.319.
  - `origin` kinds: `human` 832, `peer` 192 (190 of them with `handback: true`), `task-notification` 180, `auto-continuation` 6, `coordinator` 4.
  - `turnOrigin` values: `sdk` 495, `human` 443 plain plus 313 slash command, `peer` 191, `task_notification` 69, `auto_continuation` 6.
  - `promptSource` values: `sdk` 495, `typed` 446, `system` 361, `queued` 38, `suggestion_accepted` 35.
  - `origin` already exists on 2.1.183. `turnOrigin` and `promptSource` appear on 2.1.319 only.
  - Peer and auto-continuation entries have `isMeta: true`. Task notifications and typed prompts don't.

  [V tally]

### Issues (secondary)

- **E23. #94675 (open) reports the same gap.** `UPS` fires for agent and system-injected messages "with no prompt_source/is_meta in the payload". Comments say it is still the case on 2.1.316 and 2.1.321. One comment says an interactive hand-back reaches the hook as `<agent-message from="…">`. [issue]
- **E24. #108561 (open): some notifications skip `UPS`.** A subagent's own task notifications arrive as attachments and skip `UPS`. Main-session and `-p` notifications do go through `UPS`. [issue]

---

## 4. What this means for #16

**What the plugin can rely on**

- `UPS` fires for many sources, and the payload cannot tell them apart. That holds today and still in 2.1.337. [V]
- `prompt_id` matches across `UPS`, `Stop` and the transcript entry's `promptId` for the same turn. [V probe]
- `session_crons[].prompt` on `Stop` is documented, so matching a later prompt against it rests on a documented field. [V doc]

**The best signal at `UPS`: a small companion mod (deterministic, but undocumented)**

- The plugin could add `"modules": ["./register.js"]` to its `hooks.json`. The mod's `prompt.submit` handler sets one variable, then calls `next(e)`. The variable holds `e.origin.kind` and a hash of `e.text`. The Python hook trusts the variable only when the hash matches its own `prompt`, so a stale value from an earlier prompt is ignored. [I, built on E15 and E21]
- How to read the kinds [I]:
  - Typed: `composer` and `bridge`.
  - `sdk` is today's `-p` behaviour; treat it as typed.
  - Not typed: `task-notification`, `scheduled-trigger`, `peer`, `peer-send-message`, `channel`, `coordinator`, `auto-continuation`, `observer-activity`, `plugin`.
  - `unclassified` is ambiguous (see E15). Decide it explicitly.
- Why it is fragile:
  - `e.origin` on `prompt.submit` is not on any docs page I read.
  - Mods need v2.1.287+, and `disableAllHooks`, `--safe-mode` and `allowManagedModsOnly` turn them off.
  - The variable also reaches the Bash commands Claude runs, as documented.
  - A forked skill's `/command` doesn't go through `prompt.submit` (mods events doc).
  - It adds JavaScript to `solution/`. `claude plugin validate` passes, with a note that the plugin directory has its own rules for hooks modules. Whether the hackathon rules and `./check` accept a mod is open.

**Fallbacks at `UPS` without the mod (fragile)**

- Match the text against the wrappers in E16. They are undocumented and can change between versions. The SDK docs explicitly advise against matching on notice text (E6).
- Match the text exactly against `session_crons[].prompt` from the session's latest `Stop`. This needs the plugin to keep the last `session_crons` per session. It misses bare `/loop`, Desktop and cloud scheduled tasks, and crons restored by `--resume` before any `Stop`. It also matches a person who types a cron's prompt word for word.

**The re-check at `Stop`**

- Read the entry with `promptId == prompt_id`. Treat it as not typed when any of these hold:
  - `origin.kind` exists and is not `human`;
  - `turnOrigin` is not `human` or `sdk`;
  - `wakeupSource` is set.

  [I, built on E13, E20, E22]
- The current brief says "`origin.kind` other than `human` is not typed". That rule alone gets cron fires wrong: a local cron fire has **no** `origin`, so the rule would call it typed. Check `turnOrigin`, `isMeta` and `wakeupSource` as well. [V probe]
- `isMeta: true` marks peer messages, auto-continuations and cron fires, but not task notifications. Skill bodies are also `isMeta`, so don't use `isMeta` alone.

**What to plan for**

- When Claude Code ships the `source` field (E10), it becomes the best signal. A classifier that reads `payload.get("source")` first will pick it up without a code change. In that field, `user` covers queued messages and accepted suggestions, and `sdk` covers `-p`.

**What stays undetectable**

- At `UPS` without the mod: a scheduled run whose text isn't in a known `session_crons`. Also an SDK host's message without `origin`, which could be a person or a script.
- With or without the mod: an accepted prompt suggestion is model-written, but Claude Code counts it as the person's (`origin.kind: human`).
- A message forged to look like a typed prompt can't be caught by text alone. The opposite case is harmless: a person who types `<task-notification>` only loses a lesson.

---

## 5. Open questions worth a live probe

1. **Peer messages and hand-backs.** Is the hook's `prompt` the `Another Claude session sent a message:` form or the `<agent-message …>` form? What does the mod see, and does `session.receive` fire too? A `-p` session can post to its own socket through `CLAUDE_CODE_MESSAGING_SOCKET`.
2. **An interactive terminal session, as the final round runs it.** Use `./try-plugin` with `--setting-sources project,local` and drive it from tmux. Does a typed prompt give the mod `composer`, and does the `$.env.set` bridge still work?
3. **Bare `/loop`, `loop.md` and `ScheduleWakeup`.** What are the `session_crons` entry and the fired text? Does the transcript show `wakeupSource: loop_wakeup`?
4. **Mid-turn deliveries.** Does a task notification or peer message that arrives during a running main-session turn fire `UPS`? #108561 says a subagent's own notifications don't.
5. **Auto-continuation.** What exactly does the hook see? (Hard to trigger on purpose.)
6. **The rarer sources.** Typed `/compact`, `/goal` check-ins, `CLAUDE_CODE_RESUME_INTERRUPTED_TURN` and Desktop scheduled tasks: does `UPS` fire, and with what text?
7. **Each new release.** Has the `...!1` in the `UPS` hook input become a real `source` spread? A grep of the binary for `hook_event_name:"UserPromptSubmit",prompt:` shows it.
8. **The hackathon rules.** Do `./check` and the rules accept a JavaScript mod module inside `solution/`?
