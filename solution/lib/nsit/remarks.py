"""Skipped remarks (ADR 0010): what the person said in a turn Claude skipped, kept so that saying it again is noticed.

A skip used to keep only Claude's reason, so a rule the person gives in a task-sized way ("iOS only, I'll do the
Android tickets later") was skipped afresh every session. Now each skip keeps the person's words, redacted
(ADR 0005), in `.claude/nsit/remarks.json`: gitignored, never committed, since Claude judged them throwaway and
they may be private. The newest KEEP are kept.

The background judge gets them, numbered, with each typed message and may answer RETURNING <n>: the message says
one of them again (a **returning remark**). Stop then sends Claude back once, quoting the earlier words. A remark
that becomes a lesson is dropped; from then on, saying it again is a repeated correction of that lesson.

One remark gathers every turn that said it (`prompts`, by prompt_id), so a returning remark that is skipped again
adds a telling to it instead of a copy of itself.
"""
import json
import os
from pathlib import Path

from . import redact
from .store import _locked, _write_atomic, now

FILE = "remarks.json"
LOCK = "remarks.lock"
KEEP = 20  # the newest skipped remarks kept: one said often is still here, one said now and then has gone
WORDS_MAX = 600  # characters of the person's message kept per remark


def _file(store):
    return store.dir / FILE


def _read(store):
    try:
        data = json.loads(_file(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"next": 1, "remarks": []}
    if not isinstance(data, dict) or not isinstance(data.get("remarks"), list):
        return {"next": 1, "remarks": []}
    data["remarks"] = [r for r in data["remarks"] if isinstance(r, dict) and r.get("id") and r.get("words")]
    if not isinstance(data.get("next"), int):
        data["next"] = 1 + max((_number(r["id"]) for r in data["remarks"]), default=0)
    return data


def _write(store, data):
    data["remarks"] = data["remarks"][:KEEP]
    text = json.dumps(data, ensure_ascii=False)
    redact.guard(text, FILE)
    _write_atomic(_file(store), text)


def _number(remark_id):
    try:
        return int(str(remark_id).split("-")[1])
    except (IndexError, ValueError):
        return 0


def _words(prompt):
    """The person's message, redacted then clipped (redacting first keeps a secret's shape whole). Raises
    redact.SecretRefused if it can't be made safe: such a remark is not kept."""
    text = " ".join(redact.redact(prompt).split())
    if len(text) > WORDS_MAX:
        text = text[:WORDS_MAX].rstrip() + "…"
    redact.guard(text, "remark")
    return text


def all_remarks(store):
    """The skipped remarks, newest first."""
    return _read(store)["remarks"]


def find(store, remark_id):
    return next((r for r in all_remarks(store) if r["id"] == remark_id), None)


def keep(store, turn, verdict, returning=None):
    """Claude skipped this turn: keep the person's words. `verdict` is the judge's answer for the turn so far
    (None if it hasn't answered), `returning` the id of the remark it says this one repeats. A turn already kept
    (skipped twice: once, then again after being sent back) is not kept twice. Returns the remark, or None if
    there was nothing safe to keep. Never raises: a skip must always go through."""
    prompt, prompt_id = (turn or {}).get("prompt"), (turn or {}).get("prompt_id")
    if not isinstance(prompt, str) or not prompt.strip() or not prompt_id:
        return None
    try:
        words = _words(prompt)
        store.ensure()
        with _locked(store.dir / LOCK):
            data = _read(store)
            rest = [r for r in data["remarks"] if prompt_id not in (r.get("prompts") or [])]
            own = [r for r in data["remarks"] if prompt_id in (r.get("prompts") or [])]
            earlier = next((r for r in rest if r["id"] == returning), None) if returning else None
            if earlier is not None:  # said again: one more telling of the remark it repeats
                prompts = (earlier.get("prompts") or []) + [p for r in own for p in r.get("prompts") or []]
                # the first words stay: they are what Claude is shown as "said before"
                remark = {**earlier, "time": now(), "prompts": list(dict.fromkeys(prompts + [prompt_id]))}
                rest = [r for r in rest if r["id"] != earlier["id"]]
            elif own:
                remark = {**own[0], "judge": own[0].get("judge") or verdict}
            else:
                remark = {"id": f"R-{data['next']:04d}", "words": words, "time": now(), "first": now(),
                          "session": turn.get("session_id"), "judge": verdict, "prompts": [prompt_id]}
                data["next"] += 1
            data["remarks"] = [remark] + rest
            _write(store, data)
        return remark
    except (OSError, ValueError, redact.SecretRefused):
        return None


def drop_for_turn(store, turn, returning=None):
    """A lesson was recorded this turn: drop the remark it returned from, and any remark this very turn left
    (skipped first, recorded after being sent back). Returns the ids dropped."""
    prompt_id = (turn or {}).get("prompt_id")
    try:
        with _locked(store.dir / LOCK):
            data = _read(store)
            gone = [r["id"] for r in data["remarks"]
                    if r["id"] == returning or (prompt_id and prompt_id in (r.get("prompts") or []))]
            if gone:
                data["remarks"] = [r for r in data["remarks"] if r["id"] not in gone]
                _write(store, data)
        return gone
    except (OSError, ValueError, redact.SecretRefused):
        return []


def tellings(remark):
    """How many turns said this remark."""
    return max(1, len(remark.get("prompts") or []))
