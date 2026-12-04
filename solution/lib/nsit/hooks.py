"""Hook dispatcher: one entry point for every hook event, routed by `hook_event_name`.

Prints hook output JSON or nothing. The caller (hooks/dispatch.py) swallows every error and exits 0.
"""
import json
import os
import shlex

from . import lesson as lessonfmt
from . import render
from .approve import is_exact_nsit
from .store import Store, now, root_for_hook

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


def session_start(payload, store):
    keep = ("turn.json",) if payload.get("source") == "compact" else ()
    store.clear_state(keep=keep)
    _put_cli_on_path()
    always_on = []
    for path, fm in store.lessons():
        _sync_body(path, fm)
        if fm.get("status") == "active" and lessonfmt.is_always_on(fm):
            always_on.append(fm)
    return _context("SessionStart", render.session_start(always_on))


def user_prompt_submit(payload, store):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return None
    store.write_turn({"session_id": payload.get("session_id"), "prompt_id": payload.get("prompt_id"),
                      "prompt": prompt, "time": now()})
    return None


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
}


def _sync_body(path, fm):
    """Lesson bodies are always generated from the frontmatter; rewrite one that drifted."""
    want = lessonfmt.dump(fm)
    if path.read_text(encoding="utf-8") != want:
        path.write_text(want, encoding="utf-8")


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
