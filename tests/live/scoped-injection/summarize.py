"""Summarize the scenario: what each hook said after which tool call, and what Claude answered."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("s1", "s2", "s3", "s4"):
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
                "PostToolUse", "UserPromptSubmit"):
            text = m.get("stdout") or ""
            try:
                text = json.loads(text)["hookSpecificOutput"]["additionalContext"]
            except (ValueError, KeyError, TypeError):
                pass
            print(f"[hook {m.get('hook_name')} exit={m.get('exit_code')}] {text[:500] or '(silent)'}")
        if m.get("type") == "assistant":
            who = "subagent" if m.get("parent_tool_use_id") else "main"
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[{who} tool_use {c['name']}] {json.dumps(c['input'])[:200]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
