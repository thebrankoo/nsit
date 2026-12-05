"""Summarize the scenario: the hooks' output, the commands Claude ran, what Claude answered, and the store."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("j1", "j2", "j3", "j4", "j4b"):
    print(f"===== {name}  ({(out / f'{name}.wall.txt').read_text().strip() if (out / f'{name}.wall.txt').exists() else 'not run'})")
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
            print(f"[hook {m.get('hook_name')} exit={m.get('exit_code')}] {text[:500] or '(silent)'}")
        if m.get("type") == "assistant":
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[tool_use {c['name']}] {json.dumps(c['input'])[:240]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
print("===== store after each run")
f = out / "store-after.txt"
print(f.read_text() if f.exists() else "(none)")
