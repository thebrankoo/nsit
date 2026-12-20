"""Learned paths (ADR 0013, GH-78): the files Claude edited in a turn where a task lesson's keywords matched the
person's message, kept per lesson so that lesson comes up again on those files.

A task lesson is picked by the words of the person's message, but those words are not in every message about its
work: for a lesson about the `flag` task, the message "add a --verbose option" shares no keyword with it. So once
Claude has edited a file in such a turn, the lesson is kept against that file's path in `.claude/nsit/learned.json`:
gitignored, never committed, one entry per lesson. Learned paths are exact project-relative posix paths (what
scope.edit_target returns), compared as plain strings, never globs. Nothing here reads or writes a lesson file.

Each entry is {"rule": the lesson's rule when learned, "paths": the files, newest first, "time"}. An entry counts
only while its lesson still has the same rule: a reworded lesson starts again with no learned paths.
"""
import json
import posixpath

from . import redact
from .store import _locked, _write_atomic, now

FILE = "learned.json"
LOCK = "learned.lock"
PATHS_MAX = 20  # the newest learned paths kept per lesson
LESSONS_MAX = 200  # the lessons kept: the ones learned most recently
STORE_REL = ".claude/nsit"  # the store itself, relative to the project: never a learned path


def _file(store):
    return store.dir / FILE


def _entries(store):
    """The file as {id: {"rule", "paths", "time"}}, in the file's order. {} if it is missing, unreadable or not an
    object. Malformed entries (no rule, paths not a list of str) are skipped."""
    try:
        data = json.loads(_file(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for lid, e in data.items():
        if not isinstance(lid, str) or not isinstance(e, dict):
            continue
        rule, paths = e.get("rule"), e.get("paths")
        if not isinstance(rule, str) or not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            continue
        time = e.get("time")
        out[lid] = {"rule": rule, "paths": paths, "time": time if isinstance(time, str) else ""}
    return out


def all_learned(store):
    """The learned paths of every lesson: {id: {"rule": str, "paths": [str]}}, {} if there are none. Never raises."""
    try:
        return {lid: {"rule": e["rule"], "paths": list(e["paths"])} for lid, e in _entries(store).items()}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def record(store, lessons, rel):
    """Keep `rel`, the project-relative path Claude just edited, as a learned path of each lesson in `lessons` (a list
    of lesson frontmatters with `id` and `rule`). A lesson whose entry is missing or has another rule starts a new
    entry. Nothing is written if `rel` is not a path or is inside the store, or if there is no lesson. Never raises."""
    try:
        if not isinstance(rel, str) or not rel or not lessons:
            return None
        if rel == STORE_REL or rel.startswith(STORE_REL + "/"):
            return None
        store.ensure()
        with _locked(store.dir / LOCK):
            kept = _entries(store)
            for fm in lessons:
                lid, rule = fm.get("id"), fm.get("rule")
                if not isinstance(lid, str) or not lid or not isinstance(rule, str):
                    continue
                old = kept.pop(lid, None)  # re-inserted below, so the most recently learned lesson is last
                paths = old["paths"] if old and old["rule"] == rule else []
                paths = [rel] + [p for p in dict.fromkeys(paths) if p != rel]
                kept[lid] = {"rule": rule, "paths": paths[:PATHS_MAX], "time": now()}
            if len(kept) > LESSONS_MAX:  # drop the least recently learned; ties go to the one kept longest
                by_age = sorted(kept, key=lambda lid: kept[lid]["time"])
                for lid in by_age[:len(kept) - LESSONS_MAX]:
                    del kept[lid]
            text = json.dumps(kept, ensure_ascii=False)
            redact.guard(text, FILE)
            _write_atomic(_file(store), text)
    except (OSError, ValueError, TypeError, KeyError, redact.SecretRefused):
        return None
    return None


def applies(learned, fm, rel, folder=False):
    """Whether the learned paths in `learned` (what all_learned returned) make the lesson `fm` apply to `rel`.
    A file (folder False): `rel` is one of the lesson's learned paths. A folder (folder True, a Grep or Glob of
    `rel`): some learned path lies directly in `rel`. The whole project (`rel` "") never counts. Always False when
    there is no entry for the lesson or its rule has changed."""
    if not isinstance(learned, dict) or not isinstance(fm, dict) or not isinstance(rel, str):
        return False
    lid = fm.get("id")
    entry = learned.get(lid) if isinstance(lid, str) else None
    if not isinstance(entry, dict) or entry.get("rule") != fm.get("rule"):
        return False
    paths = entry.get("paths") or []
    if not folder:
        return rel in paths
    if not rel:
        return False
    return any(posixpath.dirname(p) == rel for p in paths)
