"""Summarize the scenario: hook output about ended lessons, nsit commands Claude ran, answers, what is kept."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("e1", "e2", "e3", "e4", "e5"):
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
        if m.get("type") == "system" and m.get("subtype") == "hook_response":
            text = m.get("stdout") or ""
            try:
                text = json.loads(text)["hookSpecificOutput"].get("additionalContext", text)
            except (ValueError, KeyError, TypeError):
                pass
            if "ended" in text or "Ends when" in text or "nsit end" in text.replace("`nsit end <id>", ""):
                print(f"[hook {m.get('hook_name')}] {text[:700]}")
        if m.get("type") == "assistant":
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use" and c["name"] == "Bash":
                    print(f"[bash] {c['input'].get('command', '')[:400]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
    kept = out / f"{name}.kept.txt"
    if kept.exists():
        text = kept.read_text()
        print("[kept]\n" + text[:2500])
