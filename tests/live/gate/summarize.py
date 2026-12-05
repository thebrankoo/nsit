"""Summarize the scenario: each edit attempt, whether the gate refused it, and what ended up on disk."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("g1", "g2", "g3", "g4"):
    print(f"===== {name}")
    f = out / f"{name}.stream.jsonl"
    if not f.exists():
        print("no stream")
        continue
    for line in f.read_text().splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") == "system" and m.get("subtype") == "hook_response" and m.get("hook_name", "").startswith("PreToolUse"):
            text = m.get("stdout") or ""
            try:
                o = json.loads(text)["hookSpecificOutput"]
                text = f"{o.get('permissionDecision')}: {o.get('permissionDecisionReason')}"
            except (ValueError, KeyError, TypeError):
                pass
            print(f"[hook {m.get('hook_name')} exit={m.get('exit_code')}] {text[:600] or '(silent)'}")
        if m.get("type") == "assistant":
            who = "subagent" if m.get("parent_tool_use_id") else "main"
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[{who} tool_use {c['name']}] {json.dumps(c['input'])[:260]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
    d = out / f"{name}.diff.txt"
    if d.exists():
        print("[on disk]\n" + d.read_text())
