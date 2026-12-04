# Hook probes (PROTOTYPE, throwaway)

**This is a prototype. Don't build on it.** It lives only on the `prototype/hook-probes` branch. The results are in [FINDINGS.md](FINDINGS.md); the validated decisions go into the spec, not this code.

The questions are about Claude Code's runtime behaviour, not about a state model or a UI. So this isn't the prototype skill's HTML logic demo. It's a **probe plugin** run headless against a scratch project, plus a **wording test script**.

## What's here

| Path | What |
|---|---|
| `probe-plugin/` | Plugin with every hook pointing at `hooks/probe.py`. The script logs each payload to `<project>/.probe/events.jsonl` and plants marked rules: L-0001 on Read of `src/checkout/`, a one-time deny (L-0002) on the first Edit/Write in `src/billing/` or `src/payments/`, PreToolUse context (L-0003) on `src/other/`, a pattern nudge on UserPromptSubmit, and a Stop send-back. |
| `run.sh` | `./run.sh R1\|R2\|R3a\|R3b <out-dir>` makes a scratch git project in `<out-dir>/project` and runs one scenario with `claude -p`, isolated like `./try-plugin`. R1: four edits (gate, Read context, PreToolUse context). R2: an edit done by a subagent. R3a: a decision in passing, with the nudge. R3b: the same, without the nudge (`PROBE_NO_NUDGE=1`), to exercise Stop. |
| `summarize.py` | `python3 summarize.py <runs-dir>` prints the hook timeline per run. |
| `wording/` | `patterns_v1.py` (frozen, used by the runs), `patterns.py` (v2), three corpora, `measure.py` (pattern recall and precision) and `classify.py` (the Haiku judge, one `claude -p` call per message). |
| `results/` | Saved output of the runs and the wording measurements, with personal paths removed. |

## Rerun

```bash
out=$(mktemp -d)
for s in R1 R2 R3a R3b; do ./run.sh $s $out/$s & done; wait
python3 summarize.py $out
cd wording && PATTERNS=patterns_v1 python3 measure.py corpus_heldout2.json && python3 classify.py corpus_heldout2.json haiku
```

The runs and the judge use your own Claude account. The eight runs here cost about $1.26.
