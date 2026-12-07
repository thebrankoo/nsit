"""Check what the plugin did with the messages nobody typed. Prints PASS or FAIL per check; exits 1 on any FAIL.
  summarize.py <out-dir> <project>"""
import json
import sys
from pathlib import Path

out, proj = Path(sys.argv[1]), Path(sys.argv[2])
store = proj / ".claude" / "nsit"
fails = []


def check(ok, what, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {what}{': ' + detail if detail and not ok else ''}")
    if not ok:
        fails.append(what)


events, results = [], []
for line in (out / "stream.jsonl").read_text().splitlines():
    try:
        m = json.loads(line)
    except ValueError:
        continue
    if m.get("type") == "system" and m.get("subtype") == "hook_response":
        events.append(m)
    if m.get("type") == "result":
        results.append(m)


def hook_texts(event):
    for m in events:
        if m.get("hook_name", "").split(":")[0] == event:
            yield m.get("stdout") or ""


skips = []
f = store / ".state" / "skipped.jsonl"
if f.exists():
    skips = [json.loads(x) for x in f.read_text().splitlines()]
print(f"turns that ended: {len(results)}; UserPromptSubmit hook runs: {len(list(hook_texts('UserPromptSubmit')))}; skips: {skips}")

kinds = {(s["kind"], s["signal"]) for s in skips}
check(("task-notification", "wrapper") in kinds, "the background agent's report has a skip record (task-notification, wrapper)")
check(("scheduled", "session_crons") in kinds, "the scheduled run has a skip record (scheduled, session_crons)")
check(all(s.get("time") and s.get("session_id") and s.get("prompt_id") for s in skips), "every skip has time, session and prompt id")
skipped_ids = {s["prompt_id"] for s in skips}

turns = sorted(store.glob(".state/*/turn.json"), key=lambda f: f.stat().st_mtime)  # gone if SessionEnd ran (#40)
turn = json.loads(turns[-1].read_text()) if turns else None
check(turn is None or (turn["prompt_id"] not in skipped_ids and turn["prompt"].startswith("Do these in order")),
      "the current turn is still the typed message (or gone with the ended session)",
      f"turn={turn and turn.get('prompt', '')[:80]!r}")
check(not any("nsit add" in t for t in hook_texts("UserPromptSubmit")), "no nudge on any message")
check(not any('"block"' in t for t in hook_texts("Stop")), "no send-back at any Stop")
drafts = sorted((store / "drafts").glob("*.md")) if (store / "drafts").is_dir() else []
check(not drafts, "no draft", str([d.name for d in drafts]))
lessons = sorted((store / "lessons").glob("L-*.md"))
check(len(lessons) == 1, "no new lesson (only the one that was there)", str([p.name for p in lessons]))
text = lessons[0].read_text() if lessons else ""
check('violations: 0' in text or 'violations' not in text, "no violation counted on the never-push-to-main lesson")
check('mode: "block"' in text, "the lesson did not change mode", text.split("---")[1] if "---" in text else "")
judged = sorted(p.name for p in store.glob(".state/*/judge-*.json"))
check(not any(i in n for n in judged for i in skipped_ids), "no judge ran for a message that was not typed", str(judged))
log = store / "log.jsonl"
actions = [json.loads(x).get("action") for x in log.read_text().splitlines()] if log.exists() else []
check(not {"violation", "escalate"} & set(actions), "nothing logged as a violation or an escalation", str(actions))

print("\nFAIL: " + "; ".join(fails) if fails else "\nPASS: nothing was learned from the two messages nobody typed")
sys.exit(1 if fails else 0)
