**Their words:**
(no new message since the last entry; this entry covers the research agent's report coming back)

**What I did:**
- The background research agent reported back. It told me it wrote `docs/research/message-sources.md`, ran two more live `claude -p` probes on Sonnet for $0.16 in total (code in `verifier/probes/prompt-origin-sources/`, output in the gitignored `verifier/runs/`), and changed no plugin code.
- I read the note and checked it for personal paths and emails: none.
- I checked its two strongest claims against the Claude Code 2.1.319 binary myself. The `UserPromptSubmit` hook input schema does declare an optional `source` field (`user`, `sdk`, `system`, `loop_wakeup`, `schedule_wakeup`, `poll_event`). The function that builds the payload spreads `...!1` where that field would go, so the field is never sent.
- I summed up the findings for them and gave my recommendation for #16: read a payload `source` field first (for when Claude Code ships it), then the wrapper text, then an exact match against the `session_crons` prompts from the last Stop. That needs no transcript read and no JavaScript mod.

**Files changed:**
- docs/research/message-sources.md (new, written by the research agent; not committed)
- verifier/probes/prompt-origin-sources/ (new, by the research agent; the verifier is outside nsit's git)

**Where it stands:** Waiting for them: they need to choose how #16 detects messages that weren't typed. Plugin code for #16 is not started yet.
