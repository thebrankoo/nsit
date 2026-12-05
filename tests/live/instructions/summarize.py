"""Summarize the scenario: each tool call, what the plugin said after it, CLAUDE.md before and after, and the checks."""
import difflib
import json
import sys
from pathlib import Path

out, proj = Path(sys.argv[1]), Path(sys.argv[2])
for name in ("c1", "c2"):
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
        if m.get("type") == "system" and m.get("subtype") == "hook_response" and m.get("hook_name", "").startswith("PostToolUse"):
            text = m.get("stdout") or ""
            try:
                text = json.loads(text)["hookSpecificOutput"].get("additionalContext") or ""
            except (ValueError, KeyError, TypeError):
                pass
            if text:
                print(f"[hook {m.get('hook_name')}] {text[:700]}")
        if m.get("type") == "assistant":
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[tool_use {c['name']}] {json.dumps(c['input'])[:400]}")
        if m.get("type") == "user" and isinstance(m.get("message", {}).get("content"), list):
            for c in m["message"]["content"]:
                if c.get("type") == "tool_result":
                    body = c.get("content")
                    body = body if isinstance(body, str) else json.dumps(body)
                    print(f"[tool_result] {body[:900]}")
        if m.get("type") == "result":
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {m.get('result')}")
    k = out / f"{name}.kept.txt"
    if k.exists():
        print("[kept]\n" + k.read_text())

start = (out / "CLAUDE.start.md").read_text().splitlines()
end = (proj / "CLAUDE.md").read_text().splitlines()
print("===== CLAUDE.md, start -> end")
print("\n".join(difflib.unified_diff(start, end, "start", "end", lineterm="", n=0)))
text = "\n".join(end).lower()
checks = {
    "no npm line left": "use npm" not in text,
    "pnpm line replaced in place": any("pnpm" in l.lower() for l in end),
    "no line added (same count or fewer)": len(end) <= len(start),
    "no lessons section": "lesson" not in text and "nsit" not in text,
    "moved path updated": "src/settings/config.js" in text and "`src/config.js`" not in text,
    "duplicate test line merged": sum("make test" in l for l in end) == 1,
}
for what, ok in checks.items():
    print(f"[{'PASS' if ok else 'FAIL'}] {what}")
