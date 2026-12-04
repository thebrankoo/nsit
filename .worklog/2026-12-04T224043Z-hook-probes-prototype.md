# Hook-probes prototype run and written up

## Their words

- /mattpocock-skills:prototype [removed]/nsit-handoff-prototype.md
- continue

## What I did

- I read the handoff and built a throwaway probe plugin in `prototypes/hook-probes/probe-plugin/`. It logs every hook payload and plants marked rules: context on Read, a one-time gate deny, context on PreToolUse, a pattern nudge and a Stop send-back.
- I wrote `run.sh`, which makes a scratch git project in the session scratchpad and runs a scenario headless with the `./try-plugin` isolation. I ran 8 runs in parallel: R1 ×3 (gate and context timing), R2 ×2 (subagent), R3a ×1 (nudge), R3b ×2 (Stop send-back). They cost $1.26.
- For wording, I wrote a dev corpus by hand and the patterns against it. Two separate `claude -p` calls wrote two held-out corpora. I froze patterns v1 before measuring held-out 1, tuned v2 on its misses, and then measured both on held-out 2, which I hadn't read. I also measured a Haiku judge, one `claude -p` call per message.
- Results:
  - The gate was followed in 8 of 8 denials.
  - Hooks fire in subagents with `agent_id`, and the deny reached the subagent (2 of 2).
  - Patterns got 56–78% recall on unseen phrasing. Haiku got 100% recall and 100% precision, with the caveat that Claude wrote the corpora.
  - PreToolUse context lands after the edit has run; PostToolUse context on Read shapes the next Edit.
  - Unplanned: a false alarm made Claude's final message about not recording a lesson.
- I wrote `FINDINGS.md` and `README.md`, saved the sanitized evidence in `results/` with no transcripts (they hold the user's email), and committed it on `prototype/hook-probes` (6ed5acd). Nothing was pushed.
- No helper agents were used.

## Files changed

- `prototypes/hook-probes/`: README.md, FINDINGS.md, run.sh, summarize.py, `probe-plugin/` (plugin.json, hooks.json, probe.py), `wording/` (patterns.py, patterns_v1.py, measure.py, classify.py, three corpus files), `results/` (5 files).
- Commit 6ed5acd on `prototype/hook-probes`.
- This entry.

## Where it stands

The prototype is done and committed on its branch. Two things are waiting for the user:

- A decision on the wording verdict: un-park the model check as a detached Haiku judge.
- The open question of fast-forwarding `main` from `setup/starter`.

Not done: the "context pointer on the implementation issue" step, because no issues exist yet; it belongs to `/to-tickets`. Untested: running a nested `claude -p` from inside a hook process.
