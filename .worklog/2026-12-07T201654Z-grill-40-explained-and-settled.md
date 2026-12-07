**Their words:**

- /mattpocock-skills:grill-me explain to me in simple tech english and grill issue 40
- yes all

**What I did:**

- I read issue #40, its triage comment, the FINDINGS.md file on `prototype/hook-probes`, and the code that handles `.state/`: session start, turn, shown record and judge verdicts.
- I explained the bug in plain terms. There is one `turn.json` per project, so session A's `nsit add` picks up session B's id and words, and B's start wipes A's "shown" record.
- I answered the needs-info question by looking at the files on disk. `CLAUDE_ENV_FILE` is per session: it is stored at `~/.claude/session-env/<session_id>/`, and this session has its own copy.
- I found three more places where state is shared: `shown.json` is keyed by agent only, `drafts.flush` at session start flushes the other session's pending turn, and `judge.forget_other_turns` deletes the other session's verdicts.
- I asked one round of six questions. They answered "yes all", which settled the following:
  - Each session gets its own folder, `.state/<sid>/`, holding turn, shown, judge verdicts and crons.
  - A session start clears only its own folder, with the compaction rule kept as it is.
  - On `SessionEnd` a session deletes its own folder. At each start, other sessions' folders untouched for 24h are swept, after any pending draft in them is flushed.
  - If `NSIT_SESSION` is missing, `nsit add` falls back to the newest turn.
  - The env-file finding gets written in `docs/research/`, with an automated two-session test and one manual check with `./try-plugin` before the merge.
  - #40 then moves to `ready-for-agent`.
- I have not changed the issue on GitHub yet.

**Files changed:** this work-log entry only.

**Where it stands:** The grilling is done and every question is settled. I'm waiting for them to confirm before I write the decisions onto #40 and relabel it.
