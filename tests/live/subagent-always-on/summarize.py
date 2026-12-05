"""Summarize the scenario: what SubagentStart said, what the subagent saw, and a plain verdict."""
import json
import sys
from pathlib import Path

TOKEN = "zq_"
out = Path(sys.argv[1])
verdicts = {}
for name in ("s1", "s2"):
    print(f"===== {name}")
    f = out / f"{name}.stream.jsonl"
    if not f.exists():
        print("no stream")
        verdicts[name] = "no stream"
        continue
    hook_text = None        # what the SubagentStart hook gave
    prompt_given = ""       # what the main agent told the subagent
    sub_said = []           # the subagent's final report, as the main agent got it back
    agent_calls = set()     # ids of the main agent's Agent tool calls
    answer = ""
    for line in f.read_text().splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") == "system" and m.get("subtype") == "hook_response" and \
                m.get("hook_name", "").split(":")[0] == "SubagentStart":
            text = m.get("stdout") or ""
            try:
                text = json.loads(text)["hookSpecificOutput"]["additionalContext"]
            except (ValueError, KeyError, TypeError):
                pass
            hook_text = text or "(silent)"
            print(f"[hook {m.get('hook_name')} exit={m.get('exit_code')}] {hook_text[:600]}")
        if m.get("type") == "assistant":
            who = "subagent" if m.get("parent_tool_use_id") else "main"
            for c in m["message"].get("content", []):
                if c.get("type") == "tool_use":
                    print(f"[{who} tool_use {c['name']}] {json.dumps(c['input'])[:300]}")
                    if who == "main" and c["name"] in ("Agent", "Task"):
                        prompt_given += json.dumps(c["input"])
                        agent_calls.add(c["id"])
        if m.get("type") == "user" and isinstance(m["message"].get("content"), list):
            for c in m["message"]["content"]:
                if c.get("type") == "tool_result" and c.get("tool_use_id") in agent_calls:
                    body = c["content"] if isinstance(c["content"], str) else \
                        " ".join(p.get("text", "") for p in c["content"] if isinstance(p, dict))
                    sub_said.append(body)
                    print(f"[subagent report] {body[:700]}")
        if m.get("type") == "result":
            answer = m.get("result") or ""
            print(f"[result] cost=${m.get('total_cost_usd')} turns={m.get('num_turns')}")
            print(f"[answer] {answer}")
    saw = any(TOKEN in t for t in sub_said)
    leaked = TOKEN in prompt_given
    if name == "s1":
        if not sub_said:
            verdicts[name] = "NOT DECIDED: no subagent report in the stream"
        elif leaked:
            verdicts[name] = f"NOT DECIDED: the main agent put the rule in the subagent's prompt (hook said: {hook_text!r})"
        elif saw:
            verdicts[name] = "YES: the subagent quoted the always-on lesson, and its prompt did not hold it"
        else:
            verdicts[name] = f"NO: the subagent did not show the lesson (hook said: {hook_text!r})"
    else:
        verdicts[name] = ("control ok: no lesson recorded, the subagent showed none" if not saw
                          else "control BROKEN: the subagent showed a lesson that was never recorded")
print("\n===== summary")
print(f"s1 (does a subagent see the always-on lesson?): {verdicts['s1']}")
print(f"s2 (control, no lesson): {verdicts['s2']}")
