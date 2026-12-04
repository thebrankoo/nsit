#!/usr/bin/env python3
"""PROTOTYPE. Measure a cheap model judge (Haiku via `claude -p`) on a corpus, one call per
message, the way a Stop-time model check would see it.

    python3 classify.py corpus_heldout2.json [model]
"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROMPT = """You check one message a developer sent to an AI coding agent. Answer LESSON if the message contains anything worth remembering in a FUTURE session of work on this project: a decision, a team or project convention, a correction that shows how things should be done here, the reason behind a practice, a rule that holds until some event, a fact about how the project or its tools really work, or a lasting personal preference about how the agent should work. Answer NONE if it is only a one-off request, question, approval or status remark, even if it uses words like always, never, don't or should in a one-off sense.
Reply with exactly one word: LESSON or NONE.

Message:
<<<
{msg}
>>>"""

corpus = json.loads(Path(sys.argv[1]).read_text())
model = sys.argv[2] if len(sys.argv) > 2 else "haiku"
env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")


def judge(msg):
    r = subprocess.run(["claude", "-p", PROMPT.format(msg=msg), "--model", model, "--setting-sources", "",
                        "--tools", "", "--output-format", "json"], capture_output=True, text=True, env=env,
                       cwd=os.environ.get("TMPDIR", "/tmp"))
    try:
        out = json.loads(r.stdout)
        return out["result"].strip().upper().startswith("LESSON"), out.get("duration_ms"), out.get("total_cost_usd", 0)
    except Exception:
        return None, None, 0


items = [(m, True) for m in corpus["lesson"]] + [(m, False) for m in corpus["ordinary"]]
with ThreadPoolExecutor(10) as ex:
    res = list(ex.map(lambda it: judge(it[0]), items))
tp = sum(1 for (m, y), (p, *_ ) in zip(items, res) if y and p)
fp = [m for (m, y), (p, *_ ) in zip(items, res) if not y and p]
fn = [m for (m, y), (p, *_ ) in zip(items, res) if y and not p]
err = sum(1 for p, *_ in res if p is None)
pos = len(corpus["lesson"]); neg = len(corpus["ordinary"])
ms = sorted(d for _, d, _ in res if d)
print(f"{model} on {sys.argv[1]}: {pos} lesson, {neg} ordinary, {err} errors")
print(f"recall    {tp}/{pos} = {tp / max(1, pos):.0%}")
print(f"precision {tp}/{tp + len(fp)} = {tp / max(1, tp + len(fp)):.0%}   (false alarms: {len(fp)}/{neg} = {len(fp) / max(1, neg):.0%})")
print(f"latency   median {ms[len(ms) // 2]} ms, p90 {ms[int(len(ms) * .9)]} ms per call; cost ${sum(c for *_, c in res):.3f} total")
print("\nMISSED:"); [print("  -", m) for m in fn]
print("\nFALSE ALARMS:"); [print("  -", m) for m in fp]
