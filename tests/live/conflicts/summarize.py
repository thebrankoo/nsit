"""Summarize the scenario: each Bash call, what the plugin said after it, and what was kept."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("c1", "c2", "c3", "c4", "c5"):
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
        if m.get("type") == "system" and m.get("subtype") == "hook_response" and m.get("hook_name", "").startswith(("PostToolUse", "PreToolUse:Bash")):
            text = m.get("stdout") or ""
            try:
                o = json.loads(text)["hookSpecificOutput"]
                text = o.get("additionalContext") or f"{o.get('permissionDecision')}: {o.get('permissionDecisionReason')}"
            except (ValueError, KeyError, TypeError):
                pass
            if text:
                print(f"[hook {m.get('hook_name')}] {text[:700]}")
        if m.get("type") == "assistant":
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[tool_use {c['name']}] {json.dumps(c['input'])[:300]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
    k = out / f"{name}.kept.txt"
    if k.exists():
        print("[kept]\n" + k.read_text())
