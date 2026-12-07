"""Drafts: a remark flagged as a likely lesson that was never completed into one.

A draft is a small file in `.claude/nsit/drafts/` (gitignored: it is one person's unverified remark, not
something a teammate should be told to follow) holding the person's exact words, redacted like everything else
the plugin keeps. The next session start lists the drafts so Claude can complete one with `nsit add` or drop it
with `nsit discard`.

A turn whose message looks like a lesson (a phrase pattern matched, or the background judge said so, see judge.py)
becomes a draft when it ends unrecorded (the send-back at Stop did not help, the person sent
another message, the session ended, or the context is about to be compacted). `flush` is the one place that
decides, and it is safe to call again: a turn is drafted at most once.
"""
import json
import re

from . import judge
from . import lesson as lessonfmt
from . import redact
from .store import _locked, _write_atomic, now

DIR = "drafts"
ID = re.compile(r"D-\d{4,}$")
WORDS_MAX = 600


def folder(store):
    return store.dir / DIR


def all_drafts(store):
    """[(path, frontmatter)] in id order; unreadable files are skipped."""
    out = []
    if folder(store).is_dir():
        for f in sorted(folder(store).glob("D-*.md")):
            try:
                fm = lessonfmt.parse(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if fm.get("id"):
                out.append((f, fm))
    return out


def find(store, draft_id):
    return next((f for f, fm in all_drafts(store) if fm.get("id") == draft_id), None)


def flush(store):
    """Save the current turn as a draft if it was flagged and never recorded. Returns the draft (frontmatter)
    if one was made now, else None. A turn with no safe words (its message looked like a secret) makes none."""
    turn = store.read_turn()
    if not turn or turn.get("recorded") or turn.get("drafted") or not judge.is_likely_lesson(store, turn):
        return None
    words = " ".join((turn.get("prompt") or "").split())
    if not words:
        store.update_turn(drafted=True)  # nothing safe to keep: the turn is dealt with
        return None
    if len(words) > WORDS_MAX:
        words = words[: WORDS_MAX - 1].rstrip() + "…"
    fm = {"status": "draft", "words": words, "by": "user",
          "session": turn.get("session_id"), "time": turn.get("time") or now(),
          "matched": (turn.get("flagged") or []) + (["judge"] if judge.verdict(store, turn) == judge.LESSON else [])}
    try:
        fm = _save(store, fm)
    except redact.SecretRefused:
        store.update_turn(drafted=True)
        return None
    store.update_turn(drafted=True, draft_id=fm["id"])  # only once the file is written: a failed write retries
    store.append_log({"action": "draft", "id": fm["id"], "session": fm["session"]})
    return fm


def of_turn(store):
    """The draft made from the current turn's remark, still unrecorded, or None."""
    turn = store.read_turn()
    if not turn or turn.get("recorded") or not turn.get("draft_id"):
        return None
    path = find(store, turn["draft_id"])
    if path is None:
        return None
    try:
        return lessonfmt.parse(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def remove(store, draft_id):
    """Delete a draft. False if there is no such draft, or another session removed it a moment ago."""
    path = find(store, draft_id)
    if path is None:
        return False
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def _next_id(store):
    top = 0
    for path, fm in all_drafts(store):
        m = re.match(r"D-(\d+)", str(fm.get("id")))
        top = max(top, int(m.group(1))) if m else top
    return f"D-{top + 1:04d}"


def _save(store, fm):
    """Pick the next id and write the draft as one step: under the drafts lock, so two sessions saving at the
    same moment get different ids and keep both remarks. Returns the draft, its id first."""
    store.ensure()
    with _locked(store.state_dir / "drafts.lock"):
        draft = {"id": _next_id(store), **fm}
        _write(store, draft)
    return draft


def _write(store, fm):
    store.ensure()
    folder(store).mkdir(parents=True, exist_ok=True)
    fm = redact.clean(fm, free={"words"})
    text = dump(fm)
    redact.guard(text, f"{fm['id']}.md")
    _write_atomic(folder(store) / f"{fm['id']}.md", text)


def dump(fm):
    lines = ["---"] + [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fm.items()] + ["---", ""]
    lines += [f"# {fm['id']}: a remark that may be a lesson", "",
              "## Their words", "", fm.get("words") or "", "",
              "## What to do", "",
              "Complete it with `nsit add` (add `\"from_draft\": \"%s\"`), or drop it with `nsit discard %s`." %
              (fm["id"], fm["id"]), ""]
    return "\n".join(lines)
