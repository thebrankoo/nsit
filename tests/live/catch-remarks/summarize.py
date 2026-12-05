"""Summarize the scenario: the hooks' output, the nsit commands Claude ran, and what Claude answered."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("c1", "c2", "c3", "c4"):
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
        if m.get("type") == "system" and m.get("subtype") == "hook_response" and m.get("hook_name", "").split(":")[0] in (
                "UserPromptSubmit", "Stop", "SessionStart", "PreCompact"):
            text = m.get("stdout") or ""
            try:
                j = json.loads(text)
                text = j.get("reason") or j["hookSpecificOutput"]["additionalContext"]
            except (ValueError, KeyError, TypeError):
                pass
            print(f"[hook {m.get('hook_name')} exit={m.get('exit_code')}] {text[:700] or '(silent)'}")
        if m.get("type") == "assistant":
            who = "subagent" if m.get("parent_tool_use_id") else "main"
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[{who} tool_use {c['name']}] {json.dumps(c['input'])[:260]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
print("===== store after each run")
f = out / "store-after.txt"
print(f.read_text() if f.exists() else "(none)")
