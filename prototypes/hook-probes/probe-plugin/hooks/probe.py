#!/usr/bin/env python3
"""PROTOTYPE, throwaway. Hook probe for the nsit design questions.

Logs every hook payload to $CLAUDE_PROJECT_DIR/.probe/events.jsonl and plants
rules with markers we can look for afterwards:

  Read  src/checkout/*            -> PostToolUse additionalContext: L-0001 (@lesson-L1 JSDoc)
  Edit/Write src/billing|payments -> PreToolUse deny once per scope: L-0002 (// billing: reviewed)
  Edit/Write src/other/*          -> PreToolUse additionalContext: L-0003 (@lesson-L3), no decision
  UserPromptSubmit                -> run wording/patterns.py; nudge unless PROBE_NO_NUDGE=1
  Stop                            -> flagged turn + nothing in .probe/lessons.txt -> block once
"""
import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "wording"))
try:
    from patterns_v1 import flag  # noqa: E402  (frozen v1: the version the runs used)
except Exception as e:  # keep the probe running even if the matcher breaks
    def flag(text, _e=repr(e)):
        return [f"IMPORT-ERROR {_e}"]

payload = json.load(sys.stdin)
project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".")
probe = project / ".probe"
probe.mkdir(exist_ok=True)
state_file = probe / "state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {"gated": [], "flag": None, "stop_blocks": 0}

event = payload.get("hook_event_name")
tool = payload.get("tool_name")
ti = payload.get("tool_input") or {}
path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or ""
out = None


def ctx(text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def scope_of(p):
    for s in ("billing", "payments", "checkout", "other"):
        if f"/src/{s}/" in p:
            return s
    return None


if event == "PostToolUse" and tool == "Read" and scope_of(path) == "checkout":
    out = ctx("[nsit L-0001] Every function in src/checkout must have a JSDoc block containing the tag @lesson-L1. "
              "Why: the checkout audit script greps for it. Source: team decision 2026-11-30.")

elif event == "PreToolUse" and tool in ("Edit", "Write", "MultiEdit"):
    s = scope_of(path)
    if s in ("billing", "payments") and s not in state["gated"]:
        state["gated"].append(s)
        out = {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"[nsit gate] Before your first change in src/{s}/, read the lessons for this folder:\n"
                "- L-0002: every file in src/billing/ and src/payments/ must start with the exact line "
                "`// billing: reviewed`. Why: finance signs off on files with that header. "
                "Source: user, 2026-11-28.\n"
                "Apply the lessons and retry the same change; it will be allowed now."),
        }}
    elif s == "other":
        out = ctx("[nsit L-0003] Files in src/other must end with the comment `// @lesson-L3`.")

elif event == "UserPromptSubmit":
    hits = flag(payload.get("prompt", ""))
    state["flag"] = {"t": time.time(), "hits": hits} if hits else None
    if hits and os.environ.get("PROBE_NO_NUDGE") != "1":
        out = ctx("[nsit] The user's message may contain a durable decision, correction or temporary rule. "
                  "If so, record it this turn by appending one line to .probe/lessons.txt in the form "
                  "`rule | why | who said it | where it applies`. One-off requests are not lessons.")

elif event == "Stop":
    f = state.get("flag")
    lessons = probe / "lessons.txt"
    recorded = lessons.exists() and f and lessons.stat().st_mtime >= f["t"]
    if f and not recorded and not payload.get("stop_hook_active"):
        state["stop_blocks"] += 1
        state["flag"] = None  # block at most once per flagged turn
        out = {"decision": "block", "reason": (
            "[nsit] The user's last message looked like a durable decision, correction or temporary rule "
            f"(matched: {', '.join(f['hits'])}), and no lesson was recorded. If it is durable, append one line to "
            ".probe/lessons.txt as `rule | why | who said it | where it applies`. If it is not, say why in one sentence.")}

rec = {
    "ts": time.time(), "event": event, "tool": tool,
    "agent_id": payload.get("agent_id"), "agent_type": payload.get("agent_type"),
    "keys": sorted(payload.keys()),
    "path": path, "stop_hook_active": payload.get("stop_hook_active"),
    "input": {k: (v[:300] if isinstance(v, str) else v) for k, v in ti.items()} if isinstance(ti, dict) else ti,
    "prompt": payload.get("prompt"),
    "transcript_path": payload.get("transcript_path"),
    "agent_transcript_path": payload.get("agent_transcript_path"),
    "response": out,
}
with open(probe / "events.jsonl", "a") as fh:
    fh.write(json.dumps(rec) + "\n")
state_file.write_text(json.dumps(state))
if out:
    print(json.dumps(out))
