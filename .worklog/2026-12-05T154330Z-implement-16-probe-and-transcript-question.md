**Their words:**
/mattpocock-skills:implement 16

(answer to my question about the transcript signal) "explain to me this so i can understadn it"

**What I did:**
- I fetched issue #16 ("UserPromptSubmit also fires for messages the person didn't type") and created the branch `feature/16-typed-messages-only` off `main`.
- I wrote a probe in the local verifier (`verifier/probes/prompt-origin/`) and ran one live `claude -p` session. The session started a background subagent and got its report back. Findings: the report's `UserPromptSubmit` payload has the same keys as a typed one, so no payload field tells them apart; at `UserPromptSubmit` neither turn's transcript entry is written yet (it is there by Stop). I wrote this into the probe's FINDINGS.md.
- I searched the Claude Code 2.1.319 binary's strings for origin kinds: scheduled runs are `task-notification` with `subkind: "scheduled-trigger"`, I found no wrapper for their text, and I found the peer message prefixes.
- I found that the issue's transcript signal conflicts with ADR 0005 ("session transcripts are never read", which a test enforces). I asked which way to go, and when asked, explained the three options in plain words. I recommended detecting by wrapper text only.
- No plugin code changed yet.

**Files changed:**
- verifier/probes/prompt-origin/run.sh, FINDINGS.md, plugin/.claude-plugin/plugin.json, plugin/hooks/hooks.json, plugin/hooks/probe.py (the verifier is kept out of nsit's git)

**Where it stands:** Waiting for them: they need to choose between wrapper-only detection, reading the transcript as the issue says (and relaxing ADR 0005), or reading it and also checking again at Stop.
