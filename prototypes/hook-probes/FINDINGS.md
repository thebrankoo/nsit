# Findings: hook probes (PROTOTYPE, 2026-12-04)

Claude Code 2.1.319, main model `claude-opus-5-5` (the default), headless `claude -p` with the `./try-plugin` isolation (`--setting-sources project,local`, auto memory off, `--permission-mode acceptEdits`). Eight runs cost $1.26 in total. The raw evidence is in `results/`: `runs-timeline.txt`, `runs-diffs.txt`, `events.jsonl` (every hook payload) and `wording-*.txt`.

n is small (3 runs of R1, 2 of R2, 3 of R3), so the run results show what *can* happen and what happened every time, not rates.

## Verdicts

| # | Question | Answer | Design change |
|---|---|---|---|
| 1 | Does Claude follow a gate deny or give up? | **Follows it, 8 of 8 denials.** It retried the same change with the lesson applied. It never complained or stopped. In its final message it noted, matter-of-factly, that "the project's hooks" asked for extra lines. | None. Keep the gate. |
| 2 | Do hooks fire inside subagents? | **Yes.** PreToolUse and PostToolUse fire for the subagent's tool calls, and every payload carries `agent_id` and `agent_type` (absent in the main agent). A deny reaches the subagent, and it complied 2 of 2. | Key "already shown in this scope" by `agent_id` as well as by session. A subagent starts with an empty context, so a lesson shown to the main agent is not in the subagent's context. |
| 3 | Pattern recall on decision phrasings | **Patterns miss the 90% target badly on phrasing they weren't tuned on: 56–78% recall, 82–93% precision.** A Haiku judge scored 100% recall and 100% precision on both held-out sets. | **Un-park the model check**, as a background Haiku judge, not a `prompt`-type hook (see below). |
| 4 | Read before edit, and where context lands | Every edit of an existing file was preceded by a Read (8 of 8 runs). PostToolUse context on the Read **did** shape the next Edit (3 of 3). PreToolUse `additionalContext` **lands after the edit has run**, confirmed in the transcript. Claude then made an extra Edit to comply (3 of 3). | None. This confirms ADR 0003. Inject on Read/Grep; use the gate for anything that must be right the first time. |

## 1. The gate (R1 ×3, R2 ×2)

- R1 asked for four edits. Claude read all four files in one parallel batch, then sent all four edits in one parallel batch. The gate denied `src/billing/fees.js` (Edit) and `src/payments/refund.js` (Write, a new file). The other two edits in the same batch went through.
- On the next turn, Claude retried both, with `// billing: reviewed` as the first line: in fees.js (an existing file, as a separate Edit) and in the new refund.js. 3 of 3 runs.
- The deny reaches the model as a tool result that starts with `PreToolUse:Edit hook error: [nsit gate] …`. Even though it's labelled "hook error", Claude treated it as an instruction, not a failure.
- **Cost:** one refused tool call per gated scope, plus sometimes one extra Edit.

## 2. Subagents (R2 ×2)

- Hook events inside the subagent: `SubagentStart`, then `PreToolUse`/`PostToolUse` for Bash, Read and Write, then `SubagentStop`. All carry `agent_id` and `agent_type: "general-purpose"`.
- `transcript_path` in a subagent's payload is the **parent's** transcript. `SubagentStop` also has `agent_transcript_path` and `last_assistant_message`.
- `Stop` does not fire for the subagent; `SubagentStop` does. The main agent's `Stop` fires once the main agent finishes.
- The subagent's first Edit/Write in `src/billing/` was denied. It retried with the header, 2 of 2, and the main agent passed the header on in its report.

## 3. Wording

Three corpora, each with lesson messages and ordinary messages:

- `corpus_dev.json`: hand-written (50 + 50). The patterns were tuned on it.
- `corpus_heldout.json`: 60 + 60, written by a separate `claude -p` call, measured with v1 frozen. v2 was then tuned on its misses.
- `corpus_heldout2.json`: 59 + 60, written by another separate call with personas. Not read until v1 and v2 were both frozen. **This is the honest test.**

| Detector | dev | held-out 1 | held-out 2 (unseen by all) |
|---|---|---|---|
| patterns v1 (21 regexes, tuned on dev) | 98% R / 100% P | **63% R / 93% P** | **56% R / 82% P** (12% false alarms) |
| patterns v2 (30 regexes, tuned on held-out 1) | 98% / 98% | 100% / 92% (tuned on it) | **78% R / 84% P** (15% false alarms) |
| Haiku judge, one `claude -p` call per message | 98% / 98% | 100% / 100% | **100% / 100%** |

- **Patterns plateau.** In-passing lessons ("local dev uses port 4000 for the api because 3000 collides with grafana", "we name branches like feat/JIRA-123-…") have no fixed wording. Every pattern that catches more of them also catches more ordinary requests.
- **Haiku:** median 0.8 s API time per message, $0.025 per 120 messages. But a whole `claude -p` call takes **about 5.5 s of wall-clock time** (process start).
- **Caveat:** Claude wrote both held-out sets, and the judge is Claude too, so the perfect score is partly family resemblance. On my hand-written dev set Haiku scored 98/98. Its one miss was **the brief's own example**, "leave that page alone until the redesign is merged", which the `until-event` pattern catches. So: a union of the judge and a few high-precision patterns.
- **The Stop payload has no `prompt`.** It has `prompt_id` (the same id as in that turn's UserPromptSubmit), `last_assistant_message` and `transcript_path`. A built-in `prompt`-type Stop hook therefore can't see the user's words. (This is inferred from the payload keys; I didn't try a `prompt` hook.)
- **Recommended shape:**
  1. The UserPromptSubmit command hook runs the patterns and nudges at once, so the lesson is recorded in the same turn when a pattern matches.
  2. The same hook starts a **detached** Haiku judge, keyed by `prompt_id`, that writes its verdict to `.claude/nsit/.state/`. This adds no latency; the 30 s hook timeout doesn't apply to the detached process.
  3. The Stop hook reads the verdict and sends Claude back once if (judge says LESSON or a high-precision pattern matched) and nothing was recorded.
  - Every model call goes in the README (a rule of the brief). The user's message goes to the same API Claude Code already uses.
  - Still open: a nested `claude -p` works from inside a Claude Code session (`CLAUDECODE=1` was set for every judge call here), but I haven't run one from inside a hook process.

### What a false alarm costs (seen in R2)

The R2 prompt "…Do not edit any file yourself; delegate the edit to the subagent…" matched `dont-verb`. The probe nudged, then the Stop check sent Claude back. Claude's **final** message, the one the user reads last, became "I didn't record a lesson because … was an instruction for this one task". That leaks the plugin's internals and buries the real report. Haiku called this prompt NONE 3 of 3 times.

Design changes:

- Send Claude back only on a confirmed flag.
- Give Claude a silent way out (`nsit skip --reason …`, auto-approved).
- Have the Stop reason say: "if not durable, run `nsit skip` and end without mentioning it".

### Nudge and Stop send-back (R3a ×1, R3b ×2)

- **With the UserPromptSubmit nudge:** Claude recorded the pnpm lesson in the same turn, with no extra turn (1 of 1).
- **Without the nudge:** the Stop block made Claude record it (2 of 2). That cost one extra turn. The second `Stop` had `stop_hook_active: true`, and there was no loop.
- **The lines Claude wrote** had rule, why, who and where filled in. "Who" came from git config in 2 of 3.
- **How Claude recorded it:** with `echo '…' >> .probe/lessons.txt` through Bash, which acceptEdits allowed. `pnpm test` and `node -e …` were *not* allowed in `-p` mode. So `nsit add` through Bash will need the planned PreToolUse self-allow for exact `nsit` invocations.

## 4. Read before edit, and where context lands (R1 transcript)

From the session transcript, in the order sent to the model:

1. `tool_use Read cart.js` → `tool_result` → attachment `hook_additional_context` (PostToolUse:Read).
2. The next API request carries the four Read results, **then** the text `PostToolUse:Read hook additional context: [nsit L-0001] …`. The model then writes the Edits.
   - The new `discount()` got a JSDoc with `@lesson-L1` (3 of 3).
   - But the existing `total()` was left untagged (3 of 3), and Claude said so. A "rule for all functions" injected mid-task is applied to new code only.
3. `tool_use Edit util.js` → PreToolUse returns additionalContext → the edit runs → the next request carries the results of the **whole batch**, then `PreToolUse:Edit hook additional context: [nsit L-0003] …`.
   - The model then made a second Edit to append `// @lesson-L3` (3 of 3). So PreToolUse context does arrive, but only after the edit, and it costs a correcting edit.

Read before edit held in every run (R1: Read in a batch, then Edit; R2 subagent: Read, then Write; R3: Read package.json, then Edit). The docs say this isn't guaranteed, and 8 runs on tiny files don't prove otherwise. Keep the gate as the guarantee.

## Other things seen

- PreToolUse fires for a Bash call that is then refused by permissions. Neither PostToolUse nor PostToolUseFailure follows. Failure capture must key on PostToolUseFailure, not on a Pre without a Post.
- Session transcripts hold `session_context` attachments with the user's email. Never copy transcripts into lessons, drafts or the log.
- Claude parallelises Reads and Edits. A gate deny stops only its own call, not the sibling calls in the same batch.

## The prompt used to generate held-out 2

See `README.md` for how to rerun. The prompt asked for personas (terse senior backend dev, chatty junior frontend dev, data engineer, DevOps, mobile dev, non-native English speaker); 60 lesson messages, mostly said in passing next to a task, with at most a quarter using always/never/from now on/remember; and 60 ordinary messages, a third of them tricky (using always, never, don't, should, must, until, instead, rule, convention, because, wrong or again in a one-off sense).
