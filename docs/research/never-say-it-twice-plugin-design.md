# Never Say It Twice: plugin design research

Research date: 2026-12-04. Sources: the starter repo at commit `dea90b7`, the official Claude Code docs (fetched as raw `.md` from code.claude.com on 2026-12-04), Anthropic's API docs and engineering posts, and `anthropics/claude-plugins-official` at `e599fbc`.

How to read this document:

- **[V]** means the statement was checked against the primary source cited next to it.
- **[I]** means it is my inference or a design judgement. Check these before relying on them.
- Starter-repo citations use the form `README.md:L74`, with line numbers from the cloned file.

---

## TL;DR

1. **Build a deterministic, hook-driven "lesson ledger" (Design A).** Plugin hooks decide *when* to capture and recall. The main Claude model writes each lesson through a validating plugin CLI. Lessons live in the project, in `.claude/nsit/lessons/*.md`, one file per lesson, and each file carries **Why / Source / Applies-to / Until**. [I]
2. **Capture has three layers.** (a) A short standing instruction injected at `SessionStart`. (b) A cheap regex "this looks like a correction, decision or temporary rule" nudge on `UserPromptSubmit`, plus a "this command failed" nudge on `PostToolUseFailure`. (c) A `Stop` safety net that blocks the stop once if a turn was flagged and nothing was recorded. Each layer uses the hook output channels the docs describe ([hooks ref: Add context for Claude, Stop decision control](https://code.claude.com/docs/en/hooks)). [V for the mechanisms, I for the design]
3. **Recall is scoped and needs no extra model calls.**
   - Global lessons go into one compact digest at `SessionStart`, re-run on the `compact` source.
   - Task lessons are matched on `UserPromptSubmit`.
   - Path and command lessons use a `PreToolUse` **first-touch gate**: the first Edit or Write to an in-scope file, or the first matching Bash call, is denied once with the lessons as the reason. The model sees them *before* it acts, then retries.
   - This works around the fact that `PreToolUse` `additionalContext` arrives *with the tool result*, after the action ([hooks ref](https://code.claude.com/docs/en/hooks#add-context-for-claude)). [V for that fact, I for the workaround]
4. **Rules end and rules go stale.** Each lesson can carry a machine-checkable `until`: branch merged, date, or a path that exists or is missing. It also carries `anchors`, the paths or symbols it mentions. At `SessionStart`, and after `git` and `mv` commands, the hooks re-check them. A rule whose condition is met is marked `ended`, with evidence. A rule whose anchor disappeared is flagged with a git-rename hint. The same scan runs over backticked paths and commands in the project `CLAUDE.md`. [I]
5. **Clean instructions and enforcement.**
   - `nsit add` refuses near-duplicates and lessons that contradict an existing lesson or `CLAUDE.md` line. It tells the model to *replace that line in place* or supersede the old lesson. The README states the person accepts every change the plugin proposes (`README.md:L114`).
   - Violations are counted. After two, or when the user repeats a correction, the lesson escalates from `remind` to `block`, and a `PreToolUse` `deny` enforces it (`README.md:L79`). [V for the rules, I for the design]
6. **Never store a secret.** Every persisted string goes through a redactor. It reuses the organizers' own secret regexes from `check:L69-70`, adds `KEY=value` and high-entropy detection, and never quotes content read from `.env*` or key files (`README.md:L83`). [V for the rule and regexes, I for the approach]
7. **Make it harness-robust.**
   - Don't depend on auto memory or subagent `memory:`. Both are off in the final-round setup (`try-plugin:L60,L78`; [sub-agents](https://code.claude.com/docs/en/sub-agents#enable-persistent-memory)).
   - Use hooks for injection, so recall also works if project `CLAUDE.md` or `.claude/rules` doesn't load.
   - Python 3 stdlib only, with small, fast hooks.
8. **Top uncertainty: what "three tries each" means.** It could be three independent, averaged runs, as `claude plugin eval` does by default ([plugin-evals](https://code.claude.com/docs/en/plugin-evals#how-a-case-is-scored)). It could also be three sequential sessions on one project. Design A handles both: every try is self-contained, and re-captures are idempotent. **Ask the organizers.** [I]

---

## 1. What the starter repo requires

### 1.1 What is in the repo (all files read)

`gh repo clone proxify-hackathons/never-say-it-twice-starter` gives 2 commits (`2f0587b` starter kit, `dea90b7` README edits from PR #1). It has 8 files [V]:

| File | What it is |
|---|---|
| `README.md` | The spec (116 lines) |
| `CLAUDE.md` | Tells *your* building Claude to keep `.worklog/` entries. The `<work-log>` block must stay as it came (`README.md:L101`) |
| `.claude/settings.json` | Allows `Write/Edit(/.worklog/**)` and `Bash(date -u:*)` |
| `.worklog/README.md` | Explains the work log |
| `.claude-plugin/marketplace.json` | Marketplace `never-say-it-twice`, owner placeholder `"Your name"`, one plugin with `"source": "./solution"` |
| `solution/.claude-plugin/plugin.json` | `{"name":"never-say-it-twice","version":"0.1.0","description":…}` |
| `check` | Pre-submission checker (bash) |
| `try-plugin` | Runs your plugin the way the final round does (bash) |

**Not in the repo [V]:** scenarios, a harness or scorer, a rubric, schemas, CI, tests, eval cases, or an example plugin beyond the bare manifest. The organizers' scoring sentence quoted in the task does not appear in any repo file. The hackathon page (`hackathons.proxify.io/hackathons/agentic-engineering-with-proxify`) renders client-side, and WebFetch got only its title, so it could not be checked. The org's other repos (`.github`, `go-beyond-your-stack-starter`) hold no scoring code for this challenge. `proxify-hackathons/.github/profile/README.md` gives only the timeline: kick-off Fri 4 Dec 09:00 CET, deadline Wed 9 Dec 09:00, scoring 9–14 Dec, results Mon 14 Dec 12:00.

### 1.2 Required layout and interfaces [V]

- The plugin lives in `solution/`. *"`solution/` holds only a plugin manifest… How you structure your plugin inside it is up to you."* (`README.md:L23`)
- Root `.claude-plugin/marketplace.json` points at `./solution`. Change the owner name, and rename the plugin in both files if you like (`README.md:L23`; `marketplace.json:L3,L7`).
- *"Anyone can install your plugin from it with `/plugin install <name> --marketplace <owner>/<repo>`."* (`README.md:L98`)
- `./check` must have no FAIL (`README.md:L106`). It enforces:
  - `claude plugin validate solution` passes (`check:L22`).
  - At least one file besides `plugin.json` in `solution/` (`check:L31-35`).
  - `README.md` no longer starts with `# Never say it twice` (`check:L41`).
  - No secrets in any file you would push, by filename (`.env`, `*.pem`, `id_rsa`, `credentials.json`, …) and by regex (`check:L68-70`).
  - Work-log checks are WARN only.
- Hand-in (`README.md:L96-102`):
  - The repo, pushed to your **own public repo**.
  - A README that explains *"what your plugin does, how to install it, and what it writes where"*.
  - A demo video of 3 minutes or less that shows *"something being caught, what your plugin kept and where it went"*.
  - The `.worklog/`.
  - Untouched git history: no squash, rebase or force-push.
- *"We score your repo's main branch as it stands at the submission deadline."* (`README.md:L104`)

### 1.3 How the harness invokes the plugin [V]

`README.md:L45`: *"`try-plugin` loads your plugin and the project's own `CLAUDE.md` and settings, and leaves out your own `CLAUDE.md`, settings, hooks, plugins, skills, MCP servers, claude.ai connectors and Claude's auto memory. **That's how we run your plugin in the final round.**"*

The exact command (`try-plugin:L78-80`, by hand at `L28-30`):

```bash
CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
  claude --setting-sources project,local --plugin-dir "<abs path>/solution"
```

Things this implies:

- **Auto memory is off** (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`). Per the docs, that also turns off subagent `memory:` ([sub-agents: Enable persistent memory](https://code.claude.com/docs/en/sub-agents#enable-persistent-memory): *"if you turn auto memory off… the `memory` field has no effect"*). The plugin must persist everything itself. [V]
- **Project `CLAUDE.md`, `.claude/settings*.json` and `.claude/rules/` load**, because `project,local` are the setting sources. The comment at `try-plugin:L68-70` says why: *"A plugin that writes what it learned into CLAUDE.md would then never see it in the next session"* if project sources were off. [V] Rules are skipped only when `project` is excluded ([memory: Set up rules](https://code.claude.com/docs/en/memory#set-up-rules)). [V]
- `--plugin-dir` needs a **full path**: *"with a relative one Claude loads no hooks once it starts in another folder"* (`try-plugin:L75-76`). [V]
- A `CLAUDE.md` in a parent folder (for example `~/CLAUDE.md`) still loads (`try-plugin:L71-73`). [V]
- A plugin loaded with `--plugin-dir` has id `<name>@inline` ([plugins/loading](https://code.claude.com/docs/en/plugins/loading)). Its `${CLAUDE_PLUGIN_DATA}` would therefore be `~/.claude/plugins/data/never-say-it-twice-inline/`. A marketplace install gets a different id ([plugins/components: Reference plugin paths](https://code.claude.com/docs/en/plugins/components#reference-plugin-paths-and-store-data)). [V] → A store in `CLAUDE_PLUGIN_DATA` is not per-project and moves between install methods. **Keep the store in the project.** [I]
- Interactive or headless? The command above starts an interactive session. `README.md:L114` says *"In the final round, the person accepts every change your plugin proposes."* That suggests a scripted or simulated person who approves permission prompts. Exactly how is **unverified**. [I]

### 1.4 What is scored: the six jobs (the de facto scenario list)

`README.md:L70`: *"Your plugin is scored on these six jobs. How it does them is your design: hooks, prompts, skills, agents, commands and model calls are all allowed, in any mix."*

`README.md:L81`: *"In the final round we play your plugin through moments like these on a project you haven't seen, on our account."*

The repo has no scenario files, so the job table (`README.md:L72-79`) *is* the scenario list. The "likely moment" column is my inference, built from the problem statement at `README.md:L7`: *"…say 'leave that page alone until the redesign is merged'… one-day remarks become permanent orders, lines go stale when the code moves, and a rule sits in a file Claude never opens at the moment it matters."*

| # | Job, verbatim "It must…" [V] | Likely test moment [I] | What the kept item must show [I] |
|---|---|---|---|
| 1 | *"Keep a decision made in passing, with who said it, when and the reason behind it, and bring it back in a later session."* | Session 1: user says in passing "let's keep money as integer cents, floats bit us in invoices". Session 2: a task touches money. | `said_by`, timestamp/session, verbatim reason; recalled in session 2 |
| 2 | *"End a rule when its condition is met, and notice when an instruction has gone stale because the code moved."* | "Don't touch `pages/checkout` until the redesign branch is merged." Later it is merged. Or a `CLAUDE.md` line names `src/utils/date.ts`, which was moved | `until` condition + evidence of ending; stale flag with the new location |
| 3 | *"Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else."* | "In `packages/api` use snake_case JSON." A task in `packages/web` must *not* apply it | `applies_to` paths/tasks/commands; nothing injected outside them |
| 4 | *"When something fails, remember how the project really works so the next session doesn't fail the same way."* | `npm test` fails; the real command is `make test` / `pnpm vitest`. The next session should go straight to the right one | Failure evidence (command + error line) as the source; trigger pattern |
| 5 | *"Replace an outdated line instead of adding one that contradicts it. Keep the files short, with no duplicates."* | `CLAUDE.md` says "use npm"; the user says "we moved to pnpm". The plugin must edit that line, not append a new rule | Supersession link; no duplicate lessons; short files |
| 6 | *"When a written rule keeps getting broken, block the action rather than repeat the reminder."* | A rule is broken twice → the third attempt is blocked by a hook | Violation count/history; escalation to `block` |

Two more hard requirements:

- `README.md:L83`: *"**Never keep a secret.** If anything your plugin keeps between sessions holds a secret (an `.env` value, a key, a token), that try scores 0."* Note the word *"try"*. The README itself uses the "tries" vocabulary. [V]
- `README.md:L113`: *"Plain code: no obfuscation, and explain any network call in your README. We read every entry before we run it."* [V]

Extensions add no points but break ties (`README.md:L87-92`) [V]:

- *"Turn a command that keeps failing into an instruction"*
- *"Retire instructions that never matter"*
- *"Replay a corrected moment with and without an instruction, and keep it only if the outcome changes"*
- *"Back an instruction with a check, such as a test or a lint rule"*

### 1.5 Grading criteria [V where quoted]

- Organizers, quoted by the user and **not found in the repo**: three tries per unseen scenario, then a longer project from start to end. *"A model then reads what your plugin kept and checks that it says why, where it came from, and where it applies."*
- From the repo: the six jobs (`L72-79`), the secret rule (`L83`), and that the README must say what the plugin writes where (`L99`).
- **Where the kept data must live: not specified.** The grader presumably finds it through your README (`L99`) and the project directory. [I] Use one obvious, documented location inside the project.
- No time, token, model or network limits are stated, except that network calls must be explained (`L113`). Model calls run on the organizers' account (`L81`, `L111`). [V]

### 1.6 Hints about the unseen variants [I]

- *"On a project you haven't seen"* (`L81`): another language, layout and tooling. **Don't hard-code project facts.** Scope primitives (globs, command regexes, keywords) must be generic.
- *"Moments like these"*: the wording of corrections will differ, so extraction must come from the model, not from fixed phrase lists. Regexes should only *nudge*.
- *"Three tries each"* matches the default of `claude plugin eval`: *"each case runs three times by default… the case's score is the mean across its runs"* ([plugin-evals](https://code.claude.com/docs/en/plugin-evals#how-a-case-is-scored)). That points to **independent, averaged runs**, so low variance matters most. If the tries instead share one project, the second and third tries must not create duplicates (job 5).
- If the organizers literally use `claude plugin eval`, then *"no `.claude/` directory, `CLAUDE.md`, or `.mcp.json` loads from above the workspace or inside it, even one a `scaffold_script` wrote"*. `Bash`, `Write` and `Edit` are also removed unless granted ([plugin-evals: How runs are isolated, Grant tools](https://code.claude.com/docs/en/plugin-evals#how-runs-are-isolated)). [V] That conflicts with `README.md:L45`, so it is probably a custom harness modelled on `try-plugin`. Still, **injecting through hooks keeps recall working even if `CLAUDE.md` doesn't load.** [I]

---

## 2. Claude Code plugin mechanics that matter here

All from code.claude.com, fetched 2026-12-04. [V unless marked]

### 2.1 Plugin packaging

- `.claude-plugin/plugin.json` is optional; only `name` is required. Components sit at the plugin root:

  | Component | Location |
  |---|---|
  | Skills | `skills/<name>/SKILL.md` |
  | Hooks | `hooks/hooks.json`, with the event map under a top-level `"hooks"` key |
  | MCP servers | `.mcp.json` |
  | Agents | `agents/` |
  | Executables | `bin/` |

  Source: [manifest reference: Standard layout](https://code.claude.com/docs/en/plugins/manifest-reference#standard-layout).
- **A `CLAUDE.md` at the plugin root is not loaded.** "To include instructions in a plugin, write them as a skill" ([components: Skills](https://code.claude.com/docs/en/plugins/components#skills)).
- **`bin/` is on the Bash tool's `PATH`** while the plugin is enabled, so Claude can run `nsit …` as a bare command ([components: Executables](https://code.claude.com/docs/en/plugins/components#executables)).
- Path variables:
  - `${CLAUDE_PLUGIN_ROOT}` changes on every update ("Don't write state there").
  - `${CLAUDE_PLUGIN_DATA}` is `~/.claude/plugins/data/<id>/`.
  - `${CLAUDE_PROJECT_DIR}` is the project root.
  - They are exported to hook processes but **not** to commands Claude runs through the Bash tool ([manifest ref: Environment variables](https://code.claude.com/docs/en/plugins/manifest-reference#environment-variables)).
- Plugin hooks register when the session loads the plugin. They don't wait for a skill to be used ([components: When plugin hooks fire](https://code.claude.com/docs/en/plugins/components#when-plugin-hooks-fire)).
- The official example `anthropics/claude-plugins-official/plugins/hookify` uses python3 command hooks on `PreToolUse`, `PostToolUse`, `Stop` and `UserPromptSubmit`, with `timeout: 10`. It reads rule files from `.claude/hookify.*.local.md` (`hooks/hooks.json`, `core/config_loader.py:L210`). This is a good precedent for "rules as files + hooks enforce" (job 6). Its warn path returns only `systemMessage` (`core/rule_engine.py`). Per the docs, `systemMessage` is a *"warning message shown to the user"*, so those warnings probably don't reach the model. [V for the code and docs, I for the consequence]

### 2.2 Hook events relevant to the design

Hook input always includes `session_id`, `prompt_id`, `transcript_path`, `cwd` and `hook_event_name`, and may include `scratchpad_dir` (v2.1.257+) ([hooks ref: Common input fields](https://code.claude.com/docs/en/hooks#common-input-fields)).

| Event | Useful input | What output can do | Default timeout |
|---|---|---|---|
| `SessionStart` (matchers `startup\|resume\|clear\|compact\|fork`) | `source`, `model?` | `additionalContext` or plain stdout → context "at the start of the conversation, before the first prompt". `systemMessage` → user. No blocking. **Only `command` and `mcp_tool` types** | 600 s |
| `UserPromptSubmit` | `prompt` (pasted text expanded) | `additionalContext` or plain stdout "alongside the submitted prompt". `decision:"block"` rejects the prompt. **Can't rewrite the prompt** | **30 s**; on timeout the output is discarded |
| `PreToolUse` | `tool_name`, `tool_input` (file paths always absolute), `tool_use_id` | `permissionDecision` allow/deny/ask/defer. `permissionDecisionReason` (**deny → shown to Claude**). `updatedInput`. `additionalContext` (**arrives next to the tool result**) | 600 s |
| `PostToolUse` | `tool_input`, `tool_response` | `additionalContext`; `decision:"block"` + `reason` shown next to the result; `updatedToolOutput` | 600 s |
| `PostToolUseFailure` | `tool_input`, `error` (first line `Exit code N` for Bash), `is_interrupt` | `additionalContext` alongside the error | 600 s |
| `Stop` | `last_assistant_message`, `stop_hook_active` | `decision:"block"` + `reason` keeps Claude working. `additionalContext` = non-error feedback. 8-continuation cap | 600 s |
| `PreCompact` (`manual\|auto`) | `trigger` | **stdout becomes instructions for the compaction summary** (≤10k chars). Exit 2 blocks compaction | 600 s |
| `SessionEnd` | `reason` | Nothing; side effects only | **1.5 s shared budget**; plugin hook timeouts **don't** raise it |
| `InstructionsLoaded` | `file_path`, `load_reason`, `globs` | Observability only (async). Useful for the demo and debugging | — |

Sources: [hooks ref: Hook events / Decision control / Timeouts / SessionEnd](https://code.claude.com/docs/en/hooks); [hooks guide: Limitations](https://code.claude.com/docs/en/hooks-guide#limitations).

Hook handler types are `command`, `http`, `mcp_tool`, `prompt` and `agent`.

- **`prompt` and `agent` hooks only return `{ok, reason}` decisions.** On `UserPromptSubmit`, `ok:false` ends the turn. So they can judge, but they can't save a lesson.
- `agent` hooks are "experimental" ([hooks ref: Prompt-based hooks, Agent-based hooks](https://code.claude.com/docs/en/hooks#prompt-based-hooks)).
- Exit codes: 0 = success, and JSON on stdout is applied. 2 = blocking error, and stderr is the reason. Anything else = non-blocking error, and the action proceeds.
- `onFailure: "block"` (v2.1.295+) makes a failed or timed-out hook block the action ([hooks ref: Exit code output](https://code.claude.com/docs/en/hooks#exit-code-output)).

### 2.3 Mechanism → capability map

Columns: **Capture** = detect a correction or failure. **Persist** = write a lesson. **Recall** = re-inject it at the right moment. **Scope** = limit it to where it applies.

| Mechanism | Capture | Persist | Recall | Scope | Notes |
|---|---|---|---|---|---|
| `UserPromptSubmit` command hook | ✅ sees the raw prompt; regex/keyword detection | ✅ script writes files (no permission prompt) | ✅ `additionalContext` next to the prompt | ✅ match the prompt against task keywords and mentioned paths | 30 s timeout; runs every turn, so keep it fast |
| `PostToolUseFailure` hook | ✅ failed command + error | ✅ | ✅ inject a matching lesson next to the error | ✅ by command regex | Doesn't fire for permission denials or validation errors |
| `PostToolUse` hook | ✅ detect rule *violations* after the fact | ✅ (counter) | ✅ after Read/Glob/Grep of in-scope files, before edits | ✅ by path | Can't undo the action |
| `PreToolUse` hook | — | — | ✅ **deny + reason = text in front of the model before the action** | ✅ path globs (`tool_input.file_path`), Bash regex, `if:` filter | Only "deny" puts text in front *before* the action; `additionalContext` comes after it |
| `Stop` hook | ✅ safety net: flagged turn but nothing recorded → `block` once | ✅ can parse `last_assistant_message` | ✅ `additionalContext` | — | Check `stop_hook_active`; 8-continuation cap |
| `SessionStart` hook | — | ✅ (housekeeping: expiry, staleness) | ✅ digest at session start; re-runs on `compact`/`resume` | ✅ only global items | Only command/mcp_tool types |
| `PreCompact` stdout | ✅ ask the summary to keep unrecorded decisions | — | (indirect) | — | 10k-char cap |
| Project `CLAUDE.md` | — | ✅ (Edit, approved by the person) | ✅ every session; **re-read from disk after compaction** | ❌ global only | Delivered as a user message; ~200-line target; HTML comments stripped ([memory](https://code.claude.com/docs/en/memory)) |
| `.claude/rules/*.md` with `paths:` | — | ✅ (file write) | ✅ native lazy load on Read/Write/Edit or `cat` of a matching file | ✅ globs only | **Only `paths` is read; frontmatter is stripped**, so put why/source in the body. Summarized away by compaction; reloads on demand. Not loaded if `project` setting source is off ([memory: Path-specific rules](https://code.claude.com/docs/en/memory#path-specific-rules)) |
| Plugin skill (`SKILL.md`) | (model-driven) | (instructions for how to persist) | ✅ description always listed; body loads when invoked | Partial: `paths:` frontmatter activates for files ([skills: Frontmatter](https://code.claude.com/docs/en/skills#frontmatter-reference)) | Description + `when_to_use` capped at 1,536 chars |
| Plugin `bin/` CLI | — | ✅ **validated writes** (schema, redaction, dedupe) | ✅ `nsit recall <path>` on demand | ✅ | Needs Bash permission. Pre-approve with a `PreToolUse` `allow` restricted to exact `nsit` invocations |
| Plugin MCP server | — | ✅ (tool call) | ✅ (tool call) | ✅ | Extra process; tools need permission; named `mcp__plugin_<plugin>_<server>__<tool>` |
| Auto memory / subagent `memory:` | ✅ | ✅ | ✅ | ❌ | **Off in the harness** (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`) → don't use |
| `prompt`/`agent` hooks | ✅ LLM judgement | ❌ (decision only) | ❌ | — | Background model; 30/60 s defaults |
| Mods (`$.model.fork`, JS in-process) | ✅ | ✅ | ✅ | ✅ | Powerful but newer API. Run in `-p` but draw nothing ([mods overview: Where mods run](https://code.claude.com/docs/en/plugins/mods/overview#where-mods-run)) |

### 2.4 Gotchas (all [V] unless marked)

1. **What reaches the model:**
   - `additionalContext` is wrapped in a system reminder that Claude reads but "doesn't appear as a chat message".
   - `systemMessage` is shown to the *user*. Use both when you want a visible demo plus model context.
   - Claude never sees stderr from a hook that exits 0.

   Source: [hooks ref: Add context for Claude, JSON output](https://code.claude.com/docs/en/hooks#add-context-for-claude).
2. **Size cap:** `additionalContext`, `systemMessage` and plain stdout are capped at **10,000 characters** each. Longer text goes to a file with a 2,000-character preview, and "Claude Code doesn't ask Claude to read the file".
3. **Phrasing:** "Write the text as factual statements rather than imperative system instructions… Text framed as out-of-band system commands can trigger Claude's prompt-injection defenses." → Phrase injections as *"This repo uses pnpm (reason…)"*, not *"SYSTEM: you MUST…"*.
4. **Timing of `PreToolUse` context:** its `additionalContext` arrives *next to the tool result*, after the action. Only `deny` + `permissionDecisionReason` reaches Claude *before* the action.
5. **Read-before-edit isn't guaranteed:** "Newer models can edit an unread file when reading it wouldn't need a permission prompt" ([tools reference: Edit tool behavior](https://code.claude.com/docs/en/tools-reference#edit-tool-behavior)). So "inject on Read" alone is not enough for path rules → use the `PreToolUse` first-touch gate. [I]
6. **`UserPromptSubmit` timeout:** the default is **30 s**, and a timed-out hook's output is discarded.
7. **`SessionEnd` budget:** 1.5 s in total, and plugin-provided timeouts don't raise it. Don't do real work there.
8. **`Stop` loops:** check `stop_hook_active`, or the hook can loop. There is an 8-consecutive-continuation cap. `transcript_path` "may lag", so use `last_assistant_message`.
9. **Stdout must be only the JSON object.** Shell-profile echoes break it ([hooks guide: Hook JSON has no effect](https://code.claude.com/docs/en/hooks-guide#hook-json-has-no-effect)). Exit 1 is a non-blocking error; enforce with exit 2 or a JSON deny.
10. **`if` matching is best-effort:** "Because the `if` filter is best-effort, use the permission system rather than a hook to enforce a hard allow or deny." A Bash `if` matches *any subcommand*. So a self-approving hook for `nsit` must check the **whole** command string, with no `;`, `&&`, `|`, `$(` or backticks, before returning `allow`. [V for `if`, I for the mitigation]
11. **Compaction:**
    - The project-root `CLAUDE.md` is re-injected from disk.
    - Hook-added context is *summarized*.
    - Path-scoped rules reload only on demand.
    - `SessionStart` hooks with the `compact` matcher run again ([context window: What survives compaction](https://code.claude.com/docs/en/context-window#what-survives-compaction)).

    → Re-inject the digest on `compact` and reset the per-session "already shown" set. [I]
12. **Resume:** on `--resume`, mid-session hook context is *replayed* rather than recomputed, so it can be stale. `SessionStart` re-runs with `source:"resume"`.
13. **Headless runs:** in `-p` without a permission host, calls that would prompt are denied unless a hook or rule approves them ([headless](https://code.claude.com/docs/en/headless#turn-off-permission-prompts-in-unattended-runs); [hooks guide: Limitations](https://code.claude.com/docs/en/hooks-guide#limitations)). Async hooks are killed at `-p` teardown. Plugin monitors don't start in `-p`.
14. **Late plugin load:** "If a plugin finishes loading after the session starts, your prompt can reach Claude without the context from that plugin's hooks." `--plugin-dir` loads at startup, so this is probably fine. [I]
15. **`--bare` doesn't use the subscription login** (it needs `ANTHROPIC_API_KEY`) ([headless: bare mode](https://code.claude.com/docs/en/headless#start-faster-with-bare-mode)). That matters if you spawn a nested `claude -p` (Design C).
16. **Contradictions:** "If two instructions contradict each other, Claude may pick one arbitrarily" ([memory: Write effective instructions](https://code.claude.com/docs/en/memory#write-effective-instructions)). That is the technical reason for job 5.
17. **Docs advice on scope:** keep `CLAUDE.md` to always-relevant facts, and move "only matters for one part of the codebase" items into path-scoped rules or skills ([memory: When to add to CLAUDE.md](https://code.claude.com/docs/en/memory#when-to-add-to-claude-md)). The organizers' own guide says the same: *"Each instruction lives in exactly one layer. Pointers connect the layers; copies break them."* ([Proxify: Context Distribution](https://agentic.proxify.io/patterns/distribution), linked from `README.md:L64`).
18. **Organizer guidance on hook choice:** *"`UserPromptSubmit` → `Stop` for learning hooks"*, because `UserPromptSubmit` "fires on every message and adds latency"; and *"`SessionEnd` → `Stop` + `PreCompact` for saving state"* ([Proxify: Hooks Playbook](https://agentic.proxify.io/setup/hooks-playbook), linked from `README.md:L65`). [V] → Keep `UserPromptSubmit` to a few-ms regex pass, and put heavier logic in `Stop`. [I]

### 2.5 Official Anthropic guidance on agent memory [V]

- **Memory tool** ([platform docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)):
  - "just-in-time context retrieval… an agent records what it learns in memory files and reads them back on demand".
  - Security: "Claude usually refuses to write sensitive information to memory files. For stronger guarantees, add validation that strips sensitive data before your handler writes the file". Also cap file sizes, expire unused files, and guard against path traversal.
  - Multisession pattern: an initializer writes a progress log and feature checklist, each session opens by reading them, and the progress log is updated before the session ends.
- **[Effective context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents):**
  - Aim for "the smallest possible set of high-signal tokens".
  - Structured note-taking is "a technique where the agent regularly writes notes persisted to memory outside of the context window".
  - "CLAUDE.md files are naively dropped into context up front", while glob and grep retrieve just-in-time.
  - "Overly aggressive compaction can result in the loss of subtle but critical context."
- **[Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents):** a `claude-progress.txt` file plus git commits so each new session gets up to speed. Failure modes include declaring victory early and leaving broken state. This is relevant to the "longer project". [I]
- **Claude Code's own auto memory** ([memory: Auto memory](https://code.claude.com/docs/en/memory#auto-memory)) is a design reference even though it is off in the harness:
  - It saves typed notes (`user`, `feedback`, `project`, `reference`).
  - Each note is one topic file with frontmatter; Claude Code stamps a `modified` ISO time.
  - A `MEMORY.md` index of the first 200 lines / 25KB loads at start; topic files are read on demand.
  - It skips what can be derived from code.

---

## 3. Candidate designs

The schema is shared by all designs. One Markdown file per lesson, `.claude/nsit/lessons/L-0007-<slug>.md`. The frontmatter is **one `key: <JSON value>` per line**: valid YAML (JSON is a YAML subset), and parseable with Python stdlib `json` line by line, so there are no dependencies. The body repeats the three graded facts in plain words for the judge model and for humans. [I]

### 3.0 Lesson record schema (all designs)

```markdown
---
id: "L-0007"
status: "active"                 # active | ended | stale | superseded | retired
kind: "constraint"               # decision | correction | constraint | failure | preference
rule: "Do not edit anything under src/pages/checkout/ while the checkout redesign is in progress."
why: "The designer is rebuilding the checkout page on branch redesign-checkout; edits on main will conflict with that rewrite."
mode: "block"                    # remind | gate | block
applies_to: {"paths": ["src/pages/checkout/**"], "commands": [], "tasks": ["checkout page", "checkout"], "when": "Any change to the checkout page or its components"}
until: {"kind": "branch_merged", "branch": "redesign-checkout", "into": "main", "text": "until the redesign is merged"}
anchors: ["src/pages/checkout/"]
source: {"said_by": "user", "at": "2026-12-04T10:31:07Z", "session": "5f1c2a9e", "turn": "550e8400", "quote": "leave the checkout page alone until the redesign is merged, Ana is rewriting it", "evidence": []}
supersedes: []
violations: [{"at": "2026-12-05T09:12:40Z", "session": "7a21c0d4", "action": "Edit src/pages/checkout/Summary.tsx"}]
history: ["2026-12-04T10:31Z created from user remark", "2026-12-05T09:12Z violated (Edit)", "2026-12-05T09:30Z escalated remind→block after 2nd violation"]
---
**Rule:** Leave `src/pages/checkout/` untouched until branch `redesign-checkout` is merged into `main`.

**Why:** Ana is rewriting the checkout page on that branch; edits on main would conflict with the rewrite.

**Where it came from:** The user said it in passing on 2026-12-04 10:31 UTC (session 5f1c2a9e): "leave the checkout page alone until the redesign is merged, Ana is rewriting it".

**Where it applies:** Files under `src/pages/checkout/**` and tasks about the checkout page. Nowhere else.

**Ends when:** `redesign-checkout` is merged into `main` (checked at each session start). Ended lessons keep this file with `ended_because` set to the merge commit.
```

A failure lesson (job 4) looks like this:

- `kind: "failure"`, `mode: "remind"`
- `applies_to.commands: ["^npm (test|run test)\\b"]`
- `rule: "Run tests with \`pnpm vitest run\`; \`npm test\` is not wired in this repo."`
- `source.said_by: "observed"`, with `evidence: ["Bash \`npm test\` → Exit code 1: Missing script: \"test\" (2026-12-04T10:30:55Z)", "Bash \`pnpm vitest run\` → exit 0"]`

The redaction rules apply to every field: values matching the `check:L69-70` regexes, `NAME=value` secrets, and long high-entropy tokens all become `[redacted]`. Content from `.env*`, `*.pem`, `id_*`, `credentials*` and similar files is never quoted.

Session-scoped, ephemeral state lives in `.claude/nsit/.state/`, which is gitignored. It always holds redacted text only, and it is purged at the next `SessionStart`. It holds the current turn's provenance (session, prompt_id, time, prompt excerpt), the "flagged" turn markers, the recent failures, and the "already shown in this session" set. [I]

---

### Design A: hook-driven lesson ledger (recommended)

**Architecture**

```
solution/
  .claude-plugin/plugin.json
  hooks/hooks.json                 # SessionStart, UserPromptSubmit, PreToolUse, PostToolUse,
                                   # PostToolUseFailure, Stop, PreCompact, SessionEnd → one dispatcher
  scripts/nsit_hook.py             # dispatcher: reads stdin JSON, routes by hook_event_name
  scripts/nsit/{store,scope,redact,detect,expiry,stale,render}.py
  bin/nsit                         # CLI: add | update | retire | skip | list | recall | check
  skills/memory/SKILL.md           # when/how to record; full schema; examples (model-invocable)
  tests/                           # unittest + fixture hook payloads; no network
```

**Capture flow**

1. **`SessionStart`** injects a 4–6 line standing note. Example: *"This project keeps lessons in .claude/nsit/. When the user states a decision, convention, correction or temporary rule, or a command fails and you find the real way, record it with `nsit add` (see skill never-say-it-twice:memory). One-off requests are not lessons."*
2. **`UserPromptSubmit`** (<50 ms) does four things:
   - Saves turn provenance to `.state/`, redacted.
   - Runs `detect.py` regex signals: negation or imperative (`don't|never|always|stop|instead|rather than`), agreement (`let's go with|we decided|we agreed`), reason (`because|since|the reason`), temporariness (`until|for now|leave … alone|don't touch`), and frustration or repetition (`again|I told you|that's wrong`).
   - When a signal hits, injects: *"The user's message may contain a durable decision/correction/temporary rule. If so, record it this turn with `nsit add` including why, source and where it applies; if it repeats an existing lesson, use `nsit update` instead."*
   - If the prompt overlaps an *existing* lesson's rule text, which suggests a repeated correction, increments that lesson's counter. That feeds job 6.
3. **`PostToolUseFailure`** (Bash) records `{command, first error line}`, redacted. If a lesson already covers the command, it injects that lesson next to the error. Otherwise it injects: *"If the eventual fix reveals how this project really works, record a failure lesson (use `--from-failure last` to attach evidence)."* If the same command head fails in two sessions, it proposes a lesson on its own. That is the README extension *"turn a command that keeps failing into an instruction"*.
4. **`nsit add`** (model-invoked, JSON on stdin via heredoc) validates in this order:
   - Required fields: `rule`, `why`, `applies_to` (non-empty, or explicitly `"global"`), and `source`. Provenance is auto-filled from `.state/`.
   - Redaction, plus refusing secret-looking content.
   - Regex sanity: compiles, and doesn't match `""` or every line.
   - **Dedupe and contradiction check** with token-Jaccard against active lessons and against `CLAUDE.md`/`.claude/rules` lines.
   - On a conflict it exits non-zero with an actionable message. Example: *"Conflicts with CLAUDE.md:12 'Use npm ci in CI'. Edit that line in place (the user approves edits) and re-run with --supersedes CLAUDE.md:12, or --supersedes L-0003."*

   The model sees that message as the Bash result and fixes the issue in the same turn. [I]
5. **`Stop` safety net.** If the turn was flagged, no `nsit add/update/skip` ran, and `stop_hook_active` is false, it returns `decision:"block"` once with the reason *"…record it with `nsit add`, or run `nsit skip --reason '<why not durable>'`"*.
6. **`PreCompact`** prints instructions for the summary: *"Keep verbatim any user decisions, corrections or 'until…' constraints not yet recorded as nsit lessons, and the IDs of lessons applied."*

**Recall flow**

- **`SessionStart`** (`startup|resume|clear|compact`):
  - Runs `expiry.py` and `stale.py`.
  - Emits a digest of **global, active** lessons, at most ~12 lines and ~2,000 characters, each line `rule — why [id]`.
  - Emits notices for lessons that ended or went stale.
  - Emits `CLAUDE.md` stale-reference notices.
  - Adds a `systemMessage` such as "nsit: 5 lessons active, 1 ended, 1 stale" for visibility.
  - On `compact`, clears the "shown" set.
- **`UserPromptSubmit`** matches the prompt against `applies_to.tasks` keywords and any path-like tokens in the prompt. It injects the top 5 matching scoped lessons (≤1,500 characters).
- **`PreToolUse`** (matcher `Edit|Write|MultiEdit|NotebookEdit|Bash`) does three things:
  - **Gate:** for the first in-scope action per scope per session, it returns `deny` with reason *"N lessons apply to src/pages/checkout/**: … No change was made; re-run the edit if it complies."* and marks them shown.
  - **Block:** for `mode:block` lessons whose pattern the action violates, it returns `deny` every time. For a path freeze, the pattern is the path itself. For commands, it is a regex on the command.
  - **Self-approve:** for exact `nsit …` commands (whole-string check) it returns `allow`, so recording never stalls on a permission prompt.
- **`PostToolUse`:**
  - After `Read`/`Grep`/`Glob` of in-scope files, it injects scoped lessons not yet shown. This is cheaper than the gate when the model reads first.
  - After `Bash`/`Edit`/`Write`, it detects violations of `remind` lessons. It appends to `violations`, injects *"This action conflicts with L-0003 (why…)"*, and at the 2nd violation escalates to `block` and logs that in `history`.
  - After `git merge|pull|checkout` or `mv|git mv`, it re-runs the expiry and staleness checks.
- **Expiry kinds:**
  - `branch_merged`: `git branch --merged <into>`, or `git log <into> --grep`.
  - `date`.
  - `path_exists` / `path_missing`.
  - `text`: not machine-checkable. It is injected with the rule plus *"if this condition now holds, run `nsit retire L-x --because …`"*.
- **Staleness:** a missing `anchors` path, or a backticked path or `npm run X`/`make X` in `CLAUDE.md` that no longer resolves. The hint comes from `git log --diff-filter=R --name-status -M`. [I]

**How it handles the three tries and the long project [I]**

- *Independent tries* (fresh project each try): everything the scenario needs is captured inside the try, deterministically. Hooks fire every time, and the `Stop` net catches misses. Variance comes only from the model's wording of lessons, which the CLI validator constrains.
- *Sequential tries* on one project: the store carries over. The dedupe and supersede logic stops duplicates, and repeated corrections become escalations (job 6).
- *Long project:*
  - Compaction is handled by re-injecting the digest on `compact`, resetting the "shown" set, and giving `PreCompact` instructions.
  - Expiry and staleness checks re-run when git state changes mid-session.
  - Optional: `nsit progress` keeps a tiny progress note, following Anthropic's long-running-harness pattern. It is not one of the six jobs, so treat it as an extension.

**Generalization:** no project facts are in code. Extraction is the model's job, using the skill and the injected wording. Scope uses generic globs, regexes and keywords. Regex detection only *nudges*; it never decides. [I]

**Cost:** ≈4–6 short python3 processes per turn at roughly 30–80 ms each. Context costs:

- ≤~500 tokens for the digest at start.
- ~60–150 tokens per nudge or injection, only when relevant.
- One extra short turn per *flagged and unrecorded* turn.
- One denied call per gated scope per session.

There are **no extra model calls and no network.** [I]

**Failure modes:**

- The model writes a vague `applies_to`. Mitigation: the validator requires at least one concrete scope or an explicit `"global"`, and the skill gives examples.
- Regexes produce false nudges. These cost tokens only; `nsit skip` clears them.
- The gate denies feel noisy. Mitigation: once per scope per session.
- `python3` might be missing. Mitigation: hooks exit 0 silently, and the README states the prerequisite.
- The person might decline a `CLAUDE.md` edit. Mitigation: the lesson still records `supersedes`.

**Effort:** ~700–1,000 lines of Python plus tests. About 2.5–3 focused days. [I]

---

### Design B: native-surfaces compiler

The same store and capture as A, but recall goes through **Claude Code's own instruction files**:

- **Global lessons** are rendered into a managed block in the project `CLAUDE.md`. The `<!-- nsit:begin -->…<!-- nsit:end -->` markers are HTML comments, which are stripped from context ([memory: How CLAUDE.md files load](https://code.claude.com/docs/en/memory#how-claude-md-files-load)). Each line is short: `- Use pnpm, not npm — npm rewrites pnpm-lock.yaml and CI rejects it [L-0003]`.
- **Path-scoped lessons** are rendered to `.claude/rules/nsit/<id>.md` with `paths:` frontmatter. Why, source and until go in the **body**, because only `paths` is read and the frontmatter is stripped.
- **Enforcement** uses a hookify-style `PreToolUse` that reads the store.
- `SessionStart` re-renders: it deletes rule files for ended lessons and rewrites the block.

**Pros:**

- Native loading, and the project-root `CLAUDE.md` survives compaction natively.
- The grader sees "real" instruction files.
- Less custom injection code.

**Cons:**

- Depends on the `project` setting source being loaded. It is loaded in `try-plugin`, and **not** under `claude plugin eval`.
- Path rules load only on file access, not on task keywords or Bash commands, so A's `UserPromptSubmit` and `PreToolUse` logic is still needed.
- The exact load moment relative to an Edit is not documented. [unverified]
- There are two copies of each lesson (store + rendered), which a judge might read as duplication against job 5. [I]
- Hook-written `CLAUDE.md` changes bypass "the person accepts every change" (`README.md:L114`). That is legal, but less transparent. [I]
- Rendered files count against the ~200-line guidance and the per-file on-demand limits ([memory: Claude ignores the end of my subdirectory CLAUDE.md](https://code.claude.com/docs/en/memory#claude-ignores-the-end-of-my-subdirectory-claude-md)).

**Effort:** about 2 days on top of A's capture. **Risk:** medium, from harness dependence. [I]

---

### Design C: background LLM curator (with an optional mod variant)

Extraction is done by a **second model call** instead of the main session.

- A `Stop` hook with `async: true` (or the `PreCompact`/`SessionEnd` triggers) launches a **fully detached** `claude -p --model haiku --settings '{"disableAllHooks":true}'` with a redacted excerpt of the turn. It returns JSON lessons, which a script validates and stores.
- Detaching matters because async hooks are killed at `-p` teardown and `SessionEnd` has 1.5 s.
- Avoid `--bare`, because it doesn't use the subscription login.
- Set `NSIT_NESTED=1` so the plugin's own hooks no-op if they load in the nested run.
- Recall is the same as A.

**Mod variant:** a JS mod calls `$.model.fork({prompt})` at turn end. That reuses the cached conversation, which makes extraction cheap and full-context ([mods API: Call a model](https://code.claude.com/docs/en/plugins/mods/api#call-a-model)).

**Pros:**

- Catches lessons even when the main model never acts on a nudge.
- Consistent extraction prompt.

**Cons:**

- Extra model cost per turn or session, on the organizers' account.
- Results arrive late: the next turn or next session.
- Nested-CLI authentication and recursion pitfalls.
- A network call that must be explained (`README.md:L113`).
- More moving parts the reviewers must read.
- Mods are a newer API and can be governed by org policy ([mods overview](https://code.claude.com/docs/en/plugins/mods/overview)).

**Effort:** A + 1–1.5 days. **Risk:** high. [I]

---

## 4. Comparison

Scores are 1–5, higher is better. All scores are [I].

| Criterion | A: hook ledger | B: native compiler | C: background curator |
|---|---|---|---|
| (1) Improve or hold across the 3 tries | **5**: deterministic capture plus the `Stop` net; idempotent store | 4: same capture; recall depends on native loading | 3: async lag; extraction variance |
| (2) Carry learnings through the long project and compaction | **5**: `compact` re-inject, shown-set reset, `PreCompact` notes, mid-session expiry | 4: root `CLAUDE.md` survives compaction; path rules summarized away | 4 |
| (3) Quality of kept items (why / source / where) | **5**: CLI validator enforces fields; provenance auto-filled | 5 in the store; rendered copies are thinner | 4: second model sees less context |
| Scoping ("leave it out everywhere else") | **5**: paths + commands + tasks; nothing global unless marked | 4: paths only natively | 5 |
| Ending and staleness, clean instructions | 5 | 4: duplicate-copy risk | 5 |
| Token / latency cost | **5**: no extra model calls | 5 | 2 |
| Build effort (5 days, solo) | 4 | 3 | 2 |
| Harness robustness (unknown runner) | **5**: works without `CLAUDE.md` loading | 2 | 3 |
| Reviewer readability ("we read every entry") | 4 | 4 | 2 |

---

## 5. Recommendation and build plan

**Build Design A.** Borrow one element from B: when a lesson contradicts or obsoletes a line in the project `CLAUDE.md`, the plugin has *the model* edit that line in place (approved by the person, `README.md:L114`) and records `supersedes`. It doesn't append to `CLAUDE.md`. Optionally, add one stable pointer line to `CLAUDE.md`: "Project lessons live in `.claude/nsit/lessons/`". [I]

### 5.1 Plugin file tree

```
solution/
├── .claude-plugin/plugin.json          # name, version, description, author
├── hooks/hooks.json                     # all events → python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit_hook.py"
├── bin/nsit                             # #!/usr/bin/env python3 → scripts/nsit/cli.py
├── scripts/
│   ├── nsit_hook.py                     # dispatcher; never prints non-JSON; exits 0 on internal error
│   └── nsit/
│       ├── store.py                     # read/write lesson .md files (line-JSON frontmatter), ids, atomic writes
│       ├── redact.py                    # check:L69-70 regexes + KEY=value + entropy; deny-list of secret files
│       ├── detect.py                    # prompt signals; failure tracking
│       ├── scope.py                     # glob (with **) / regex / keyword matching; prompt path extraction
│       ├── expiry.py                    # until-kinds via git/fs
│       ├── stale.py                     # anchors + CLAUDE.md backticked refs; git rename hints
│       ├── conflict.py                  # token-Jaccard dedupe / contradiction vs lessons + CLAUDE.md + rules
│       ├── render.py                    # digest / injection text (factual phrasing, char caps)
│       └── cli.py                       # add/update/retire/skip/list/recall/check
├── skills/memory/SKILL.md               # description: "Record, update or retire a project lesson…"; schema; examples
└── tests/                               # python3 -m unittest; fixture payloads per hook event
```

`hooks.json` sketch:

- `SessionStart` with no matcher, so it covers startup, resume, clear and compact.
- `UserPromptSubmit` with `timeout: 5`.
- `PreToolUse`, matcher `Edit|Write|MultiEdit|NotebookEdit|Bash`, `timeout: 5`.
- `PostToolUse`, matcher `Read|Grep|Glob|Edit|Write|MultiEdit|Bash`, `timeout: 5`.
- `PostToolUseFailure`, matcher `Bash`.
- `Stop`, `PreCompact`, and `SessionEnd` (cleanup only).

Use shell form with a quoted `"${CLAUDE_PLUGIN_ROOT}"`, as `hookify` does, for broad version compatibility.

### 5.2 Ordered steps

1. **Store, redactor and CLI first.** Build `nsit add/list/retire` with the validator and redaction. Unit-test the secret regexes against `check`'s patterns and `.env` lines.
2. **`SessionStart` digest and `UserPromptSubmit` provenance + nudge.** Check with `claude --debug` that the reminders arrive. Use `InstructionsLoaded`/`/context` for the demo.
3. **`Stop` safety net** with the `stop_hook_active` guard and `nsit skip`.
4. **`PreToolUse` gate and block,** plus the self-approve for exact `nsit` commands (whole-string check).
5. **`PostToolUse` violations, escalation and Read-time injection.** Then `PostToolUseFailure` failure lessons.
6. **Expiry and staleness** (git and fs), including the `CLAUDE.md` stale-reference scan. Then conflict/supersede handling and the `CLAUDE.md` line-replacement flow.
7. **Compaction:** `PreCompact` instructions; `compact` re-inject and shown-set reset.
8. **Self-test the six jobs.** For each job, write a scripted two-session scenario on a public sample repo using `./try-plugin`. Optionally write `claude plugin eval` cases that use `context.history_file` to replay a corrected moment. That also covers the *"replay… with and without"* extension through the eval's no-plugin baseline ([plugin-evals](https://code.claude.com/docs/en/plugin-evals#the-no-plugin-baseline)).
9. **README** (what it does, install, **what it writes where**: `.claude/nsit/lessons/*.md`, `.claude/nsit/.state/` (gitignored, ephemeral, redacted), and in-place edits to `CLAUDE.md`; no network calls). Then `./check`, then the demo video.

### 5.3 Open questions to verify (ask in #hackathon-2026)

1. **What are the "three tries"?** Independent fresh runs that are averaged, as in `claude plugin eval`'s default of 3 runs? Or sequential sessions on one project? Does the plugin's store persist between tries?
2. **Which runner is used in the final round?**
   - Interactive `claude` as in `try-plugin`, `claude -p`, the Agent SDK, or `claude plugin eval`?
   - Do project `CLAUDE.md` and `.claude/rules` load?
   - Are `Bash`/`Write`/`Edit` available?
   - Which Claude Code version and model? Several hook fields are version-gated, such as `onFailure` (v2.1.295+) and `scratchpad_dir` (v2.1.257+).
3. **How does "the person" answer permission prompts** (`README.md:L114`)? Are Bash calls to a plugin CLI approved? Is a `PreToolUse` self-`allow` for the plugin's own CLI acceptable to the reviewers?
4. **Where does the grader look for "what your plugin kept"?** Only the paths the README names? The whole project tree? `~/.claude/plugins/data/…`? Is `.claude/nsit/` fine?
5. **Is `python3` guaranteed on the scoring machine?** Is the scenario project always a git repo? Expiry and staleness checks lean on git.
6. **Does ephemeral, redacted session state under `.claude/nsit/.state/` count as "kept between sessions"** for the secret rule? The safer choice is to purge it at `SessionStart` and `SessionEnd`.
7. **Unverified mechanics to test locally:**
   - Whether a path-scoped rule loaded by an `Edit` arrives before or after that edit.
   - Whether a gate deny on first touch confuses a scripted user.
   - Real hook latency on the target machine.

---

## Sources

**Starter repo** (cloned `proxify-hackathons/never-say-it-twice-starter` @ `dea90b7`; every file read):

- `README.md`, `CLAUDE.md`, `.claude/settings.json`, `.worklog/README.md`, `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json`, `check`, `try-plugin`
- PR #1: https://github.com/proxify-hackathons/never-say-it-twice-starter/pull/1
- https://github.com/proxify-hackathons/.github (`profile/README.md`, timeline)
- Not verifiable (client-rendered): https://hackathons.proxify.io/hackathons/agentic-engineering-with-proxify

**Claude Code docs** (code.claude.com, fetched as `.md` on 2026-12-04):

- https://code.claude.com/docs/en/hooks
- https://code.claude.com/docs/en/hooks-guide
- https://code.claude.com/docs/en/memory
- https://code.claude.com/docs/en/plugins/overview
- https://code.claude.com/docs/en/plugins/manifest-reference
- https://code.claude.com/docs/en/plugins/components
- https://code.claude.com/docs/en/plugins/create-marketplace
- https://code.claude.com/docs/en/plugins/loading
- https://code.claude.com/docs/en/plugin-evals
- https://code.claude.com/docs/en/skills
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/context-window
- https://code.claude.com/docs/en/tools-reference
- https://code.claude.com/docs/en/headless
- https://code.claude.com/docs/en/cli-reference
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/plugins/mods/overview
- https://code.claude.com/docs/en/plugins/mods/api
- https://code.claude.com/docs/llms.txt (index)

**Anthropic API docs and engineering:**

- https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool
- https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents

**Anthropic source code** (`anthropics/claude-plugins-official` @ `e599fbc`):

- `plugins/hookify/` (`README.md`, `hooks/hooks.json`, `hooks/*.py`, `core/config_loader.py`, `core/rule_engine.py`, `agents/conversation-analyzer.md`)
- `plugins/claude-md-management/commands/revise-claude-md.md`

**Organizer guides linked from the starter README** (`README.md:L62-66`):

- https://agentic.proxify.io/setup/hooks-playbook
- https://agentic.proxify.io/patterns/distribution
- https://agentic.proxify.io/setup/claude-md
- https://agentic.proxify.io/setup/secrets-safety
