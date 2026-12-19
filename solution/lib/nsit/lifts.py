"""Pending lifts (ADR 0012, issue #75): a gate or block lesson that Claude was refused ending or changing.

When Claude runs `nsit end`, `nsit add --update` or `nsit add --supersedes` on a gate or block lesson, the CLI refuses
and changes nothing (only the person lifts or changes those). The reply to the person may never say so, and then
nobody learns of it. So the refusal also keeps a pending lift in `.claude/nsit/lifts.json`: gitignored, never
committed, one entry per lesson, the newest KEEP. The person's own successful end, update or supersede of that lesson
drops it. Nothing here writes the log or a lesson file.

Each entry is {"id", "rule", "mode", "asked" ("end", "update" or "supersede"), "words" (the person's message of that
turn, redacted and clipped, or None), "time", "session"}.
"""
import json

from . import redact
from .store import _locked, _write_atomic, now

FILE = "lifts.json"
LOCK = "lifts.lock"
KEEP = 20  # the newest pending lifts kept: one per lesson, so this is more lessons than one person refuses at once
WORDS_MAX = 300  # characters of the person's message kept per lift


def _file(store):
    return store.dir / FILE


def _read(store):
    """The pending lifts, newest first. [] if the file is missing or unreadable; malformed entries are skipped."""
    try:
        data = json.loads(_file(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [e for e in data if isinstance(e, dict) and isinstance(e.get("id"), str) and e.get("id")]


def _write(store, entries):
    entries = entries[:KEEP]
    text = json.dumps(entries, ensure_ascii=False)
    redact.guard(text, FILE)
    _write_atomic(_file(store), text)


def _words(prompt):
    """The person's message, redacted then clipped (redacting first keeps a secret's shape whole). Raises
    redact.SecretRefused if it can't be made safe."""
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    text = " ".join(redact.redact(prompt).split())
    if len(text) > WORDS_MAX:
        text = text[:WORDS_MAX].rstrip() + "…"
    redact.guard(text, "lift")
    return text


def all_lifts(store):
    """The pending lifts, newest first ([] if there are none)."""
    return _read(store)


def record(store, fm, asked, turn):
    """Keep a pending lift for the gate or block lesson `fm`, which Claude was refused `asked` ("end", "update" or
    "supersede") in the turn `turn`. A newer one for the same lesson replaces the older. Returns the entry, or None
    if it could not be kept. Never raises: the refusal goes through either way."""
    try:
        turn = turn or {}
        entry = {"id": fm["id"], "rule": fm.get("rule"), "mode": fm.get("mode"), "asked": asked,
                 "words": _words(turn.get("prompt")), "time": now(), "session": turn.get("session_id")}
        store.ensure()
        with _locked(store.dir / LOCK):
            rest = [e for e in _read(store) if e["id"] != entry["id"]]
            _write(store, [entry] + rest)
        return entry
    except (OSError, ValueError, TypeError, KeyError, redact.SecretRefused):
        return None


def drop(store, ids):
    """Remove the pending lifts of these lesson ids: the person ended, updated or superseded them. Returns the ids
    that had one. Never raises."""
    try:
        if not ids or not _file(store).exists():
            return []
        with _locked(store.dir / LOCK):
            entries = _read(store)
            gone = list(dict.fromkeys(e["id"] for e in entries if e["id"] in ids))
            if gone:
                _write(store, [e for e in entries if e["id"] not in ids])
        return gone
    except (OSError, ValueError, TypeError, redact.SecretRefused):
        return []


GATED = ("gate", "block")  # the modes only the person lifts or changes (ADR 0012)


def pending(store):
    """The pending lifts still in force, newest first, as [(entry, fm)]. A lift stays only while its lesson is
    still there (active or stale), still a gate or block lesson, and still has the rule it had when the lift was
    kept. Any other lift (its lesson ended, superseded, deleted, lowered to remind, or re-ruled) is pruned from the
    file and not returned. Never raises: [] on error."""
    try:
        if not _file(store).exists():
            return []
        with _locked(store.dir / LOCK):
            entries = _read(store)
            if not entries:
                return []
            lessons = {fm.get("id"): fm for _, fm in store.lessons()
                       if fm.get("status") in ("active", "stale") and fm.get("mode") in GATED}
            found = []
            for entry in entries:
                fm = lessons.get(entry["id"])
                if fm is not None and fm.get("rule") == entry.get("rule"):
                    found.append((entry, fm))
            if len(found) != len(entries):
                _write(store, [entry for entry, _ in found])
        return found
    except (OSError, ValueError, TypeError, KeyError, redact.SecretRefused):
        return []
