"""The lesson file: frontmatter with one `key: <JSON value>` per line (valid YAML, parsed line by line),
and a body under five fixed headings, always generated from the frontmatter."""
import json
import re
from datetime import datetime

from . import render
from . import scope as scope_

KEYS = ["id", "status", "mode", "rule", "why", "source", "scope", "until", "anchors", "violations",
        "supersedes", "target", "polarity", "evidence", "ended", "stale"]
OPTIONAL = {"target", "polarity", "evidence", "ended", "stale"}  # written only when set
FREE_TEXT = {"rule", "why", "source.words", "until.text", "evidence.command", "evidence.error", "evidence.worked",
             "ended.reason"}  # redacted; every other field is only checked
INPUT_FREE_TEXT = FREE_TEXT | {"source", "until"}  # `source` and `until` may also be given as plain text

INPUT_KEYS = {"rule", "why", "source", "scope", "until", "anchors", "target", "polarity"}
SCOPE_LISTS = ("paths", "commands", "tasks")
WORDS_MAX = 600  # characters of the person's words kept in a lesson (as in drafts and remarks)
RULE_MAX, WHY_MAX, UNTIL_TEXT_MAX, TARGET_MAX, BY_MAX = 300, 600, 200, 80, 40  # `nsit add` refuses text over these (until: any kind)
LIST_MAX = {"scope.paths": 20, "scope.commands": 10, "anchors": 20}  # entries a list may hold
ENTRY_MAX = 200  # characters in one path, command pattern or anchor
TASK_KEYWORDS = (2, 5)  # a task scope is 2 to 5 lowercase single words
MODE_ORDER = {"block": 0, "gate": 1, "remind": 2}  # most enforced first
UNTIL_FIELD = {"branch_merged": "branch", "date": "date", "path_exists": "path", "path_missing": "path", "text": "text"}
UNTIL_KINDS = set(UNTIL_FIELD)  # each kind names one field
UNTIL_EXAMPLES = {"branch_merged": {"kind": "branch_merged", "branch": "feature/redesign"},
                  "date": {"kind": "date", "date": "2026-12-24"},
                  "path_exists": {"kind": "path_exists", "path": "docs/migration-done.md"},
                  "path_missing": {"kind": "path_missing", "path": "src/legacy"},
                  "text": {"kind": "text", "text": "the redesign has shipped"}}
UNTIL_EXAMPLE = ", ".join(json.dumps(UNTIL_EXAMPLES[k]) for k in sorted(UNTIL_EXAMPLES))
NEVER = re.compile(r"\b(never(?!\s+mind\b)|must not|mustn'?t)", re.I)  # wording that makes a rule hard
# A rule that says to leave the files alone, as opposed to "never use floats in them".
FREEZE = re.compile(
    r"\b(?:never|not|don'?t|mustn'?t)\s+(?:to\s+)?(?:edit|change|touch|modify|write|add|delete|remove|rename|"
    r"commit|alter|update|create)\b"
    r"|\bleave\b.{0,60}\balone\b|\boff.?limits\b|\bfrozen\b|\bfreeze\b|\buntouched\b|\bhands off\b"
    r"|\bread.?only\b|\bno (?:edits|changes)\b", re.I)
# Wording that forbids something ("use pnpm, not npm", "avoid", "instead of"): a command matching the lesson's
# regex breaks it only then. Without it the regex only says where the lesson applies ("after git merge, push").
FORBIDS = re.compile(r"\b(?:never(?!\s+mind\b)|not|no longer|avoid|instead of|rather than|stop)\b|n't\b", re.I)
ESCALATE_AFTER = 2  # violations after which a lesson that keeps being broken moves up a mode
NOT_STATED = "not stated"  # the `why` of a lesson the person gave no reason for: shown as "no reason given"

EXAMPLE = ('{"rule": "...", "why": "...", "source": {"by": "user", "words": "<their words>"}, '
           '"scope": {"paths": ["src/billing/**"]}}')


# Characters that str.splitlines() treats as a line break but json.dumps(ensure_ascii=False) leaves as they are.
_LINE_BREAKS = {"\u0085": "\\u0085", "\u2028": "\\u2028", "\u2029": "\\u2029"}


def _one_line_json(value):
    """One JSON value on one line. U+2028, U+2029 and U+0085 are written as escapes (the JSON means the same)
    so that no reader that cuts lines on them can split a field in two."""
    return json.dumps(value, ensure_ascii=False).translate(str.maketrans(_LINE_BREAKS))


def dump(fm):
    lines = ["---"]
    for k in KEYS:
        if k in OPTIONAL and fm.get(k) is None:
            continue
        lines.append(f"{k}: {_one_line_json(fm.get(k))}")
    for k in fm:  # keys someone added by hand are kept, after the known ones
        if k not in KEYS:
            lines.append(f"{k}: {_one_line_json(fm[k])}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + render.body(fm)


MODES = set(MODE_ORDER)
STATUSES = {"active", "stale", "ended", "superseded"}
LOWERCASED = ("mode", "status")  # a person may write them in capitals
OBJECT_KEYS = ("scope", "source", "until", "evidence", "ended", "stale")  # an object, or null: never a word or a list


class Unreadable(ValueError):
    """A value that looks like JSON (it starts with `[`, `{` or a quote) but is not."""


def _value(raw):
    """One value of a frontmatter line: JSON if it is JSON, else the plain YAML string it is (`mode: gate`). A
    value that starts like JSON but is not (a trailing comma, a missing quote) is not guessed at."""
    raw = raw.strip()
    try:
        return json.loads(raw)
    except ValueError:
        if raw[:1] in ('[', '{', '"'):
            raise Unreadable(raw) from None
        return raw


def read(text):
    """(frontmatter, unreadable) of a lesson file: the frontmatter as a dict, and the keys it holds a line for that
    the plugin cannot read, in file order. A line that can't be read is left out of the dict, never guessed at.
    `mode` and `status` are lowercased; a `mode` or `status` that is not one the plugin knows, and a `scope`
    (or other object) that is a word or a list, count as unreadable. Raises ValueError if there is no frontmatter."""
    # Not splitlines(): it also cuts at U+2028, U+2029 and U+0085, which can sit inside a field. A "\r" is stripped below.
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise ValueError("no frontmatter")
    fm, bad, last = {}, [], None
    for line in lines[1:]:
        if line.strip() == "---":
            for k in LOWERCASED:
                if isinstance(fm.get(k), str):
                    fm[k] = fm[k].lower()
            for k, ok in (("mode", MODES), ("status", STATUSES)):
                if k in fm and fm[k] not in ok:
                    bad.append(k)
            bad += [k for k in OBJECT_KEYS if fm.get(k) is not None and not isinstance(fm[k], dict)]
            return fm, list(dict.fromkeys(bad))
        if line[:1] in (" ", "\t", "-") and line.strip():  # YAML block style: the value of the line above
            if last is not None:
                fm.pop(last, None)
                bad.append(last)
            continue
        key, sep, value = line.partition(":")
        if not sep or key.lstrip().startswith("#"):
            continue
        last = key.strip()
        try:
            fm[last] = _value(value)
        except Unreadable:
            fm.pop(last, None)
            bad.append(last)
    raise ValueError("unterminated frontmatter")


def parse(text):
    """Frontmatter of a lesson file as a dict. Raises ValueError if there is none."""
    return read(text)[0]


UNREADABLE, MISSING = render.UNREADABLE, render.MISSING  # what is wrong with a line: the two kinds of problem
CHANGES_WHAT_IT_DOES = ("status", "mode", "rule", "scope")  # the plugin always writes these; without one the lesson
# would be hidden, weakened, applied everywhere or crash a command. Any other missing line changes nothing.


def missing(fm):
    """The keys among CHANGES_WHAT_IT_DOES that `fm` has no line for. A `scope` of null counts as missing: the
    plugin never writes one. (A key whose line can't be read is not in `fm` either: `read` reports it.)"""
    return [k for k in CHANGES_WHAT_IT_DOES if k not in fm or (k == "scope" and fm[k] is None)]


def mode_rank(fm):
    return MODE_ORDER.get(fm.get("mode"), MODE_ORDER["remind"])


def is_failure(fm):
    return (fm.get("source") or {}).get("by") == "failure"


def ended_time(fm):
    """When an archived lesson ended, as the ISO text the plugin writes ("" if not known), to sort by."""
    ended = fm.get("ended") if isinstance(fm.get("ended"), dict) else {}
    return str(ended.get("time") or "")


def ended_reason(fm):
    """Why an archived lesson ended. The plugin always writes `ended.reason` (a superseded lesson's is "superseded
    by L-…"); the fallbacks are for an archive file edited by hand, whose `ended` may be missing or not an object."""
    ended = fm.get("ended") if isinstance(fm.get("ended"), dict) else {}
    if ended.get("reason"):
        return str(ended["reason"])
    if fm.get("superseded_by"):
        return f"superseded by {fm['superseded_by']}"
    return str(fm.get("status") or "ended")


def is_always_on(fm):
    """No path, task or command scope. A lesson scoped to commands comes up after the first matching command of
    the session, and next to its errors, not in the always-on digest (README, "Show"): the digest would use up
    the one reminder it gets before the command runs."""
    scope = fm.get("scope") or {}
    return not (scope.get("paths") or scope.get("tasks") or scope.get("commands"))


def is_freeze(fm):
    """True if the rule says to leave the files alone ("Do not change files in src/legacy/")."""
    return bool(FREEZE.search(fm.get("rule") or ""))


def forbids_command(fm):
    """True if a command matching the lesson's regex goes against it: the lesson was learned from a failure, or
    its rule or the person's words forbid something ("not", "never", "avoid", "instead of", ...). Otherwise the
    regex only says where the lesson applies: "after a git merge, push main" is not broken by the merge."""
    if (fm.get("evidence") or {}).get("command"):
        return True
    words = (fm.get("source") or {}).get("words") if isinstance(fm.get("source"), dict) else ""
    return bool(FORBIDS.search(f"{fm.get('rule') or ''} {words or ''}"))


def freezes_paths(fm):
    """True if the lesson has paths and its rule is to leave the files in them alone ("Do not change files in
    src/legacy/"). The plugin can check an edit against that."""
    return bool((fm.get("scope") or {}).get("paths") and is_freeze(fm))


def checkable(fm):
    """True if the plugin can tell from an action whether it breaks the lesson: the lesson names a command
    regex and forbids the command (forbids_command), or a target with a polarity, or paths and the rule is to
    leave them alone (a rule like "never use floats in src/billing/" is about what is written there: it needs a
    target). Only such a lesson is ever blocked; any other caps at gate."""
    scope = fm.get("scope") or {}
    return bool((scope.get("commands") and forbids_command(fm)) or (fm.get("target") and fm.get("polarity"))
                or freezes_paths(fm))


def states_never(words):
    """True if the person's words say "never" or "must not". Claude's own rule text does not count: a "never"
    Claude chose to write must not make a plain preference start in block (#69)."""
    return bool(NEVER.search(words or ""))


def hardest_mode(fm):
    """The mode a lesson that keeps being broken (or is stated with "never", or is a checkable leave-alone rule)
    rises to: block if it can be checked, else gate."""
    return "block" if checkable(fm) else "gate"


class Invalid(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def from_input(data, turn, lesson_id, time, failure=None):
    """Build a new lesson's frontmatter from what Claude sent to `nsit add`. `failure` is the kept failure the
    lesson was learned from (`from_failure`), whose command and error line become its evidence.
    Raises Invalid with every problem found, each saying how to fix it."""
    if not isinstance(data, dict):
        raise Invalid([f"the lesson must be one JSON object, like {EXAMPLE}"])
    problems = []
    unknown = sorted(set(data) - INPUT_KEYS)
    if unknown:
        problems.append(f"unknown keys {', '.join(unknown)}: use only {', '.join(sorted(INPUT_KEYS))}")

    rule = _text(data.get("rule"))
    if not rule:
        problems.append('missing rule: give the rule as one sentence, e.g. "rule": "Keep money as integer cents."')
    why = _text(data.get("why"))
    if not why:
        problems.append('missing why: give the person\'s reason, e.g. "why": "Float rounding broke invoice totals.", '
                        'or "why": "not stated" if they gave none')

    _too_long("rule", rule, RULE_MAX, 'Say it in one sentence, e.g. "Keep money as integer cents."', problems)
    _too_long("why", why, WHY_MAX, "Give the one reason it exists, e.g. \"Float rounding broke invoice totals.\"", problems)

    source = _source(data.get("source"), problems)
    if source:
        _too_long("source.by", source["by"], BY_MAX, 'Use "user", or "failure" for a failed command.', problems)
    scope = _scope(data.get("scope"), problems)
    until = _until(data.get("until"), problems)
    if until:
        name = UNTIL_FIELD[until["kind"]]
        _too_long(f"until.{name}", until[name], UNTIL_TEXT_MAX,
                  'Name the one thing that ends it, e.g. "until the redesign is merged".' if name == "text"
                  else "Shorten it.", problems)
    anchors = data.get("anchors") or []
    if not (isinstance(anchors, list) and all(isinstance(a, str) for a in anchors)):
        problems.append('anchors must be a list of paths, e.g. "anchors": ["src/billing/fees.js"]')
    else:
        _list_too_long("anchors", anchors, problems)
    if scope:
        _list_too_long("scope.paths", scope["paths"], problems)
        _list_too_long("scope.commands", scope["commands"], problems)
    evidence = _evidence(failure, source, scope, problems)
    target, polarity = _target_polarity(data.get("target"), data.get("polarity"), problems)
    _too_long("target", target, TARGET_MAX, 'Use a short phrase, e.g. "package manager".', problems)
    if problems:
        raise Invalid(problems)

    fm = {
        "id": lesson_id,
        "status": "active",
        "mode": "remind",
        "rule": rule,
        "why": NOT_STATED if no_reason(why) else why,
        "source": _fill_source(source, turn, time),
        "scope": scope,
        "until": until,
        "anchors": anchors,
        "violations": 0,
        "supersedes": None,
        "target": target,
        "polarity": polarity,
        "evidence": evidence,
    }
    # A leave-alone rule on paths counts as stated with "never": remind would show it only after the first
    # forbidden edit, and the plugin can check it.
    if states_never(source["words"]) or freezes_paths(fm):
        fm["mode"] = hardest_mode(fm)
    return fm


def _too_long(field, text, limit, advice, problems):
    """Refuse text over `limit` characters rather than cut it: a cut rule could lose its meaning, and Claude
    can say it shorter."""
    if text and len(text) > limit:
        problems.append(f"{field} is {len(text)} characters; the limit is {limit}. {advice}")


def _list_too_long(name, items, problems):
    """Refuse a list with more entries than a lesson needs, or an entry too long to be a path or a pattern."""
    if len(items) > LIST_MAX[name]:
        problems.append(f"{name} has {len(items)} entries; the limit is {LIST_MAX[name]}. "
                        "A lesson that needs more is too broad: split it, or use a wider glob or pattern.")
    longest = max((len(i) for i in items), default=0)
    if longest > ENTRY_MAX:
        problems.append(f"an entry of {name} is {longest} characters; the limit is {ENTRY_MAX}. Shorten it.")


POLARITIES = ("forbid", "require")


def _target_polarity(target, polarity, problems):
    """`target` names the one thing a rule is about ("package manager"), `polarity` says whether the rule
    forbids or requires it. Both are optional; together they let `nsit add` find a contradiction for certain."""
    if target is not None and not _text(target):
        problems.append('target must be a short phrase naming the one thing the rule is about, '
                        'e.g. "target": "package manager"')
    if polarity is not None and polarity not in POLARITIES:
        problems.append('polarity must be "forbid" or "require": whether the rule forbids or requires its target')
        polarity = None
    return (_text(target) or None), polarity


def _evidence(failure, source, scope, problems):
    """What a lesson learned from a failed command keeps: the command, its error line and what worked. A
    failure lesson must name its failure, and be scoped to the command."""
    if failure is None:
        if source and source["by"] == "failure":
            problems.append('a lesson learned from a failed command needs "from_failure": "F-0001", the id the '
                            'plugin gave when it offered the failure, so the failing command and its error stay '
                            'as evidence')
        return None
    command = failure.get("command") or ""
    if scope is not None and not scope_.command_matches(scope.get("commands") or [], command):
        problems.append(f'a lesson from a failed command is scoped to the command: scope.commands must be a list of '
                        f'regexes that match `{command}`, e.g. "scope": {{"commands": [' +
                        json.dumps(scope_.command_hint(command)) + ']}')
    return {"command": failure.get("command"), "error": failure.get("error"), "worked": failure.get("worked"),
            "failure": failure.get("id"), "session": failure.get("session"), "time": failure.get("time")}


def _text(v):
    return " ".join(v.split()) if isinstance(v, str) else ""


def no_reason(why):
    """True if `why` says the person gave no reason: "not stated", in any case, with or without a trailing period.
    Read at input (stored as NOT_STATED) and at render time (a hand-edited file may hold "Not stated")."""
    return _text(why).lower().rstrip(".") == NOT_STATED


def _source(v, problems):
    if isinstance(v, str) and v.strip():
        return {"by": "user", "words": v.strip()}
    if isinstance(v, dict) and _text(v.get("by")):
        return {"by": _text(v["by"]), "words": v.get("words") if isinstance(v.get("words"), str) else ""}
    problems.append('missing source: say who said it and their words, e.g. '
                    '"source": {"by": "user", "words": "keep money as integer cents"} '
                    '(by is "user", or "failure" for a command that failed)')
    return None


def _scope(v, problems):
    hint = ('give paths, commands or tasks, e.g. "scope": {"paths": ["src/billing/**"]}, '
            'or "scope": {"always": true} for a rule that applies everywhere')
    if not isinstance(v, dict):
        problems.append("missing scope: " + hint)
        return None
    lists = {}
    for k in SCOPE_LISTS:
        items = v.get(k) or []
        if not (isinstance(items, list) and all(isinstance(i, str) and i.strip() for i in items)):
            problems.append(f"scope.{k} must be a list of strings")
            items = []
        lists[k] = [i.strip() for i in items]
    lists["tasks"] = _keywords(lists["tasks"], problems)
    extra = set(v) - set(SCOPE_LISTS) - {"always"}
    if extra:
        problems.append(f"unknown scope keys {', '.join(sorted(extra))}: " + hint)
    named = any(lists.values())
    if v.get("always") is True and named:
        problems.append('scope: use either {"always": true} or paths/commands/tasks, not both')
    elif v.get("always") is not True and not named:
        problems.append("empty scope: " + hint)
    return lists


def _keywords(words, problems):
    """Task keywords, lowercased. A message brings the lesson up when it contains one as a whole word, so
    each must be a single word, and the lesson needs 2 to 5 of them: one is too narrow, many match everything."""
    if not words:
        return words
    low = list(dict.fromkeys(w.lower() for w in words))
    lo, hi = TASK_KEYWORDS
    if any(not re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", w) for w in low):
        problems.append('scope.tasks must be single words (letters, digits, - or _), e.g. "tasks": ["checkout", "cart"]: '
                        'a message brings the lesson up when it contains one of them as a whole word')
    elif not lo <= len(low) <= hi:
        problems.append(f'scope.tasks needs {lo} to {hi} keywords, not {len(low)}, e.g. "tasks": ["checkout", "cart"]')
    return low


def _until(v, problems):
    if v is None or v == "":
        return None
    if isinstance(v, str):
        return {"kind": "text", "text": v.strip()}
    if not (isinstance(v, dict) and v.get("kind") in UNTIL_KINDS):
        problems.append(f"until must be text (\"until the redesign is merged\") or one of {UNTIL_EXAMPLE}")
        return None
    kind, field = v["kind"], UNTIL_FIELD[v["kind"]]
    extra = sorted(set(v) - {"kind", field})
    value = v.get(field)
    if extra:
        problems.append(f'until of kind {kind} has only the field "{field}", not {", ".join(extra)}')
    if not (isinstance(value, str) and value.strip()):
        problems.append(f'until of kind {kind} needs "{field}"'
                        f'{" (a day written YYYY-MM-DD)" if kind == "date" else ""}, e.g. {json.dumps(UNTIL_EXAMPLES[kind])}')
        return None
    value = value.strip()
    if kind == "date":
        day = normal_date(value)
        if day is None:
            problems.append('until.date must be a day written YYYY-MM-DD, e.g. "date": "2026-12-24"')
        else:
            value = day  # 2026-12-5 is kept as 2026-12-05, so it compares right as text
    elif kind == "branch_merged" and not _is_branch(value):
        problems.append('until.branch must be a branch name (letters, digits, . _ - /), e.g. "branch": "feature/redesign"')
    elif kind in ("path_exists", "path_missing") and not is_inside(value):
        problems.append(f'until.path must be a path inside the project, relative to its top folder, '
                        f'e.g. "path": "docs/migration-done.md" (not {value!r})')
    return {"kind": kind, field: value}


def normal_date(text):
    """The day written YYYY-MM-DD with its zeros (2026-12-5 gives 2026-12-05), or None if it is not a day."""
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()  # not strftime: %Y is unpadded below year 1000 on Linux
    except ValueError:
        return None


def _is_branch(text):
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", text)) and ".." not in text and not text.endswith(("/", ".lock"))


def is_inside(text):
    parts = text.replace("\\", "/").split("/")
    return not (text.startswith(("/", "~")) or re.match(r"[A-Za-z]:", text) or ".." in parts)


def _fill_source(source, turn, time):
    """Fill session, time and the person's exact words from the current turn's session state."""
    out = {"by": source["by"], "time": time, "session": None, "words": source["words"]}
    if turn:
        out["session"] = turn.get("session_id")
        prompt = turn.get("prompt") or ""
        if source["by"] == "user" and prompt:
            said = source["words"].strip()
            out["words"] = said if said and said in prompt else prompt
    out["words"] = _clip(out["words"], WORDS_MAX)  # a pasted paragraph must not make a lesson file of 100 KB
    return out


def _clip(text, n):
    text = text.strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"
