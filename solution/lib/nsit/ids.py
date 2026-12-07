"""Lesson ids are unique across active and archived lessons together (issue #38).

Two lessons can end up with one id: two merged branches that each recorded L-0002, a lesson file copied or made by
hand. (Two `nsit add` runs at the same moment cannot: `nsit add` picks the id and writes the file under the lessons
lock.) `renumber` finds such duplicates and renumbers them. The lesson with the earlier `source.time` keeps the id,
ties broken by file name; each other one gets the next free id, its file renamed with the same slug. The choice uses
only file contents, so every clone of a merge makes the same renames and their commits merge cleanly.

A `supersedes` or `superseded_by` link that named the old id follows the renumbered lesson only when both sides
agree on it (and no other lesson with that id does); an ambiguous link is left as it is. Every renumber and every
link rewritten is logged; earlier log lines are never edited. A file with a line the plugin can't read is never
rewritten, so it is never renumbered either: it is held back anyway (see Store.unreadable)."""
import re

from . import lesson as lessonfmt
from . import redact
from .store import _slug as slug

ID = re.compile(r"L-(\d+)")


def renumber(store):
    """Renumber every duplicate id under the lessons lock. Returns [(old id, new id, rule, path)], one per lesson
    renumbered; empty when every id is unique. The lock is taken only when a duplicate is found (and the
    search repeated under it): the usual session start, with none, writes nothing at all."""
    if not duplicates(_records(store)):
        return []
    with store.locked():
        recs = _records(store)
        groups = duplicates(recs)
        if not groups:
            return []
        top = _highest(store, recs)
        plan = []  # (record, old id, new id)
        for lesson_id in sorted(groups, key=_number):
            for rec in groups[lesson_id][1:]:
                if rec["writable"]:
                    top += 1
                    plan.append((rec, lesson_id, f"L-{top:04d}"))
        links = _links(recs, groups, plan)  # worked out on the ids as they were before any rename
        done, moved = [], {}
        for rec, old, new in plan:
            path = _rename(store, rec, old, new)
            if path:
                done.append((old, new, rec["fm"].get("rule") or "", path))
                moved[id(rec)] = new
        for rec, key, old, by in links:
            if id(by) in moved:
                _relink(store, rec, key, old, moved[id(by)])
        return done


def find(store):
    """{id: [file names]} of the ids more than one lesson has, without changing anything (`nsit list`)."""
    return {i: [r["path"].name for r in group] for i, group in duplicates(_records(store)).items()}


def duplicates(recs):
    """{id: [records]} for every id held by more than one lesson, each list ordered keeper first."""
    groups = {}
    for rec in recs:
        groups.setdefault(rec["fm"]["id"], []).append(rec)
    return {i: sorted(g, key=_order) for i, g in groups.items() if len(g) > 1}


def _records(store):
    """Every lesson with a readable id, active and archived: {"path", "fm", "writable"}."""
    recs = [{"path": f, "fm": fm, "writable": not problems} for f, fm, problems in store._read_lessons()]
    for f in sorted(store.archive_dir.glob("*.md")) if store.archive_dir.is_dir() else []:
        try:
            fm, bad = lessonfmt.read(f.read_text())
        except (OSError, ValueError):
            continue
        recs.append({"path": f, "fm": fm, "writable": not bad and not lessonfmt.missing(fm)})
    return [r for r in recs if isinstance(r["fm"].get("id"), str) and ID.fullmatch(r["fm"]["id"])]


def _order(rec):
    """Who keeps an id: the earliest `source.time` (a lesson without one comes last), then the file name, then
    the folder (an active and an archived file of the same name)."""
    source = rec["fm"].get("source")
    when = source.get("time") if isinstance(source, dict) else None
    return (not isinstance(when, str), when if isinstance(when, str) else "", rec["path"].name, str(rec["path"]))


def _number(lesson_id):
    """The number in an id: 2 for L-0002."""
    return int(ID.fullmatch(lesson_id).group(1))


def _highest(store, recs):
    """The highest id number in use, by file name (any file, readable or not) and by id."""
    top = max((_number(r["fm"]["id"]) for r in recs), default=0)
    for f in store.dir.rglob("L-*.md") if store.dir.is_dir() else []:
        m = ID.match(f.name)
        if m:
            top = max(top, int(m.group(1)))
    return top


def _links(recs, groups, plan):
    """[(record, key, old id, renumbered record)]: each link that names a duplicate id and that exactly one
    lesson holding that id agrees with, where that lesson is the one renumbered."""
    moving = {id(rec) for rec, _, _ in plan}
    out = []
    for rec in recs:
        fm = rec["fm"]
        named = [("superseded_by", fm.get("superseded_by"))]
        named += [("supersedes", i) for i in fm.get("supersedes") or [] if isinstance(i, str)]
        for key, old in named:
            if old not in groups or rec in groups[old]:
                continue
            agree = [g for g in groups[old] if _agrees(g["fm"], key, fm.get("id"))]
            if len(agree) == 1 and id(agree[0]) in moving and rec["writable"]:
                out.append((rec, key, old, agree[0]))
    return out


def _agrees(other, key, lesson_id):
    """Whether `other` names `lesson_id` back: it supersedes the lesson that says it was superseded by it, or it
    was superseded by the lesson that says it supersedes it."""
    if key == "superseded_by":
        return lesson_id in (other.get("supersedes") or [])
    return other.get("superseded_by") == lesson_id


def _rename(store, rec, old, new):
    """Write the lesson under its new id and file name, then remove the old file. The new path, or None if it
    could not be done (logged: the duplicate stays until it can be, and never in two places)."""
    path = rec["path"]
    rest = path.name[len(old):] if path.name.startswith(old + "-") else f"-{slug(rec['fm'].get('rule') or '')}.md"
    target = path.with_name(new + rest)
    try:
        _, fm = store.write_lesson({**rec["fm"], "id": new}, target)
    except (OSError, redact.SecretRefused) as e:
        store.log_skipped_write(old, "renumber", e)
        return None
    try:
        path.unlink()
    except OSError as e:
        target.unlink(missing_ok=True)
        store.log_skipped_write(old, "renumber", e)
        return None
    rec["path"], rec["fm"] = target, fm
    store.append_log({"action": "renumber", "id": old, "to": new, "file": target.name, "was": path.name})
    return target


def _relink(store, rec, key, old, new):
    """Point one link (`key` of the lesson `rec`) that named `old` at `new`, the id its lesson was renumbered to.
    A superseded lesson's ended reason ("superseded by L-0002") follows it."""
    fm = dict(rec["fm"])
    if key == "superseded_by":
        fm["superseded_by"] = new
        ended = fm.get("ended")
        if isinstance(ended, dict) and ended.get("reason") == f"superseded by {old}":
            fm["ended"] = {**ended, "reason": f"superseded by {new}"}
    else:
        fm["supersedes"] = [new if i == old else i for i in fm["supersedes"]]
    try:
        _, fm = store.write_lesson(fm, rec["path"])
    except (OSError, redact.SecretRefused) as e:
        store.log_skipped_write(fm.get("id"), "relink", e)
        return
    rec["fm"] = fm
    store.append_log({"action": "relink", "id": fm.get("id"), "key": key, "from": old, "to": new})
