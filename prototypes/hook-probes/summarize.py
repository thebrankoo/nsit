#!/usr/bin/env python3
"""PROTOTYPE. Print a compact timeline per run: hook events, what the probe answered,
and Claude's final message.   python3 summarize.py <runs-dir> [run-name ...]"""
import json, sys
from pathlib import Path

root = Path(sys.argv[1])
names = sys.argv[2:] or sorted(p.name for p in root.iterdir() if p.is_dir())
for name in names:
    d = root / name
    print(f"\n######## {name}")
    model = None
    final = None
    for line in open(d / "stream.jsonl"):
        m = json.loads(line)
        if m.get("type") == "system" and m.get("subtype") == "init":
            model = m.get("model")
        if m.get("type") == "result":
            final = m
    print("model:", model, "| turns:", final and final.get("num_turns"), "| cost $", final and round(final.get("total_cost_usd", 0), 3))
    for line in open(d / "project/.probe/events.jsonl"):
        r = json.loads(line)
        if r["event"] in ("SessionEnd",):
            continue
        p = r["path"].split("/project/")[-1] if r["path"] else ""
        who = f"[sub {r['agent_type']}:{(r['agent_id'] or '')[:6]}]" if r.get("agent_id") else "[main]"
        resp = r["response"]
        tag = ""
        if resp:
            h = resp.get("hookSpecificOutput", {})
            tag = h.get("permissionDecision") or ("ctx" if h.get("additionalContext") else "") or resp.get("decision", "")
            tag = f"  -> {tag.upper()}"
        extra = ""
        if r["event"] == "Stop":
            extra = f" stop_hook_active={r['stop_hook_active']}"
        if r["event"] == "PreToolUse" and r["tool"] == "Agent":
            extra = " " + (r["input"].get("subagent_type") or "") + ": " + (r["input"].get("prompt") or "")[:80].replace("\n", " ")
        print(f"  {who:18} {r['event']:18} {r['tool'] or '':6} {p}{extra}{tag}")
    print("final:", (final or {}).get("result", "")[:600].replace("\n", "\n       "))
