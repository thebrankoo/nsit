# Triage #16: UserPromptSubmit fires for messages the person didn't type

**Their words:**

- `/mattpocock-skills:triage issue 16` (first try; I stopped when they turned down my first two shell commands)
- `/mattpocock-skills:triage issue 16` (sent again after switching the model to Opus 5.5 and effort to high)

**What I did:**

- I read issue #16. It is labelled `needs-triage`, has no comments, and is part of #1.
- I read `solution/lib/nsit/hooks.py` (`user_prompt_submit`), `solution/hooks/hooks.json`, ADR 0004, the glossary entry for Source, `verifier/probes/hook-io/FINDINGS.md` and `verifier/docs/research.md`. There is no `.out-of-scope/` folder, so no earlier rejection exists.
- I checked whether the fix already exists. It doesn't: the handler treats any string `prompt` as the person's message. The patterns, the background judge, the nudge and the repeated-correction count all run on it.
- I read the 8 `UserPromptSubmit` payloads logged on `prototype/hook-probes`. All were typed prompts with the same keys. No probe has captured a non-typed one.
- A web-fetch helper agent read the hooks doc. It reported that the doc lists scheduled tasks (including `/loop`), background subagents reporting back, and messages from other sessions as things that fire `UserPromptSubmit`. It also reported that the doc names no field that tells these apart from a typed prompt. The helper said it got the section as an extracted summary rather than word for word.
- I gave a recommendation (bug; settle the fallback by grilling, then `ready-for-agent`) and am waiting for their decision. Nothing posted to GitHub and no labels changed.

**Files changed:** this work-log entry only.

**Where it stands:** Waiting for them: they need to pick the triage outcome before I label the issue or post a brief.
