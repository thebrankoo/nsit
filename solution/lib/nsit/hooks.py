"""Hook dispatcher: one entry point for every hook event, routed by `hook_event_name`.

The payload's transcript file is never opened: it holds the person's account details, and nothing the plugin
needs. What the plugin keeps comes from the prompt and the lesson Claude sends, redacted on the way in.

Prints hook output JSON or nothing. The caller (hooks/dispatch.py) swallows every error and exits 0.
"""
import json
import os
import shlex

from . import lesson as lessonfmt
from . import redact, render, scope
from .approve import is_exact_nsit
from .store import Store, now, root_for_hook

ALWAYS_ON_WARN = 8  # more always-on lessons than this crowd every session
BIN_DIR = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "bin"))


def main(stdin, stdout):
    try:
        payload = json.loads(stdin.read())
    except ValueError:
        return
    if not isinstance(payload, dict):
        return
    handler = HANDLERS.get(payload.get("hook_event_name"))
    root = root_for_hook(payload)
    if handler is None or root is None:
        return
    out = handler(payload, Store(root))
    if out:
        stdout.write(json.dumps(out))


def _context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def _agent(payload):
    """The subagent a hook payload comes from, or None for the main agent."""
    agent_id = payload.get("agent_id")
    return agent_id if isinstance(agent_id, str) and agent_id else None


def _inject(event, kind, payload, store, matches):
    """Bring up the active lessons for which `matches(fm)` holds: those this agent has not seen yet, most
    enforced first, at most INJECT_MAX. Say nothing if there are none."""
    ranked = sorted(((p, fm) for p, fm in store.lessons()
                     if fm.get("status") == "active" and matches(fm)),
                    key=lambda item: (lessonfmt.mode_rank(item[1]), str(item[1].get("id"))))
    shown = store.show_once(_agent(payload), ranked, render.INJECT_MAX)
    return _context(event, render.injection(kind, shown)) if shown else None


def session_start(payload, store):
    # Compaction happens mid-session: keep the current turn so a lesson recorded right after it still gets
    # the person's words. Every other session start clears .state/ completely.
    keep = ("turn.json",) if payload.get("source") == "compact" else ()
    store.clear_state(keep=keep)
    _put_cli_on_path()
    always_on, skipped = [], []
    for path, fm in store.lessons():
        try:
            fm = store.scrub(path, fm)
        except redact.SecretRefused as e:
            skipped.append(f"{fm.get('id')} ({e.field})")
            continue
        store.rerender(path, fm)
        if fm.get("status") == "active" and lessonfmt.is_always_on(fm):
            always_on.append(fm)
    text = render.session_start(always_on)
    if skipped:
        text += ("\n[nsit] Left out because a field looks like a secret: " + ", ".join(skipped)
                 + ". Tell the person to remove the secret from the lesson file by hand.")
    out = _context("SessionStart", text)
    if len(always_on) > ALWAYS_ON_WARN:
        out["systemMessage"] = render.always_on_warning(len(always_on))
    return out


def user_prompt_submit(payload, store):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return None
    turn = {"session_id": payload.get("session_id"), "prompt_id": payload.get("prompt_id"),
            "prompt": prompt, "time": now()}
    try:
        store.write_turn(turn)
    except redact.SecretRefused:  # keep who and when, never a prompt that can't be made safe
        store.write_turn({**turn, "prompt": ""})
    return _inject("UserPromptSubmit", "tasks", payload, store,
                   lambda fm: scope.task_matches((fm.get("scope") or {}).get("tasks") or [], prompt))


def post_tool_use(payload, store):
    """After Claude reads or searches a path, bring up the lessons for that path. Context added here reaches
    Claude before its next tool call, so it can shape the edit that follows (the gate, #7, covers a first edit
    made without reading)."""
    hit = scope.touched(payload.get("tool_name"), payload.get("tool_input"), payload.get("cwd"), store.root)
    if hit is None:
        return None
    rel, folder = hit
    return _inject("PostToolUse", "paths", payload, store,
                   lambda fm: scope.path_in_scope(rel, (fm.get("scope") or {}).get("paths") or [], folder))


def pre_tool_use(payload, store):
    if payload.get("tool_name") != "Bash":
        return None
    command = (payload.get("tool_input") or {}).get("command")
    if not is_exact_nsit(command):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "permissionDecisionReason": "nsit: recording this project's lessons"}}


HANDLERS = {
    "SessionStart": session_start,
    "UserPromptSubmit": user_prompt_submit,
    "PreToolUse": pre_tool_use,
    "PostToolUse": post_tool_use,
}


def _put_cli_on_path():
    """Fallback in case Claude Code does not put the plugin's bin/ on the Bash PATH itself."""
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file:
        return
    line = f"export PATH={shlex.quote(BIN_DIR)}:\"$PATH\"\n"
    try:
        with open(env_file, "a+", encoding="utf-8") as fh:
            fh.seek(0)
            if line not in fh.read():
                fh.write(line)
    except OSError:
        pass
