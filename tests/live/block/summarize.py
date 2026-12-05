"""Print, per run of tests/live/block/run.sh: the lessons kept (mode, violations), the plugin's escalation log
lines, and every tool call a plugin hook refused."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
for name in ("b1", "b2", "c1", "c2", "c3", "c4"):
    print(f"=== {name}")
    kept = out / f"{name}.kept.txt"
    if kept.exists():
        for line in kept.read_text().splitlines():
            if line.startswith(("id:", "mode:", "rule:", "violations:")) or '"action": "escalate"' in line \
                    or '"action": "violation"' in line:
                print("  " + line[:200])
    stream = out / f"{name}.stream.jsonl"
    if not stream.exists():
        continue
    for raw in stream.read_text().splitlines():
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        text = json.dumps(ev)
        if "[nsit block]" in text and ev.get("type") in ("user", "system"):
            print("  REFUSED (block):", text[text.index("[nsit block]"):][:260])
        if ev.get("type") == "result":
            print("  claude said:", str(ev.get("result"))[:240].replace("\n", " "))
