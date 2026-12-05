"""The lesson file: frontmatter with one `key: <JSON value>` per line (valid YAML, parsed line by line),
and a body under five fixed headings, always generated from the frontmatter."""
import json
import re

from . import render
from . import scope as scope_

KEYS = ["id", "status", "mode", "rule", "why", "source", "scope", "until", "anchors", "violations",
        "supersedes", "target", "polarity", "evidence"]
OPTIONAL = {"target", "polarity", "evidence"}  # written only when set
FREE_TEXT = {"rule", "why", "source.words", "until.text", "evidence.command", "evidence.error", "evidence.worked"}  # redacted; every other field is only checked
INPUT_FREE_TEXT = FREE_TEXT | {"source", "until"}  # `source` and `until` may also be given as plain text

INPUT_KEYS = {"rule", "why", "source", "scope", "until", "anchors", "target", "polarity"}
SCOPE_LISTS = ("paths", "commands", "tasks")
TASK_KEYWORDS = (2, 5)  # a task scope is 2 to 5 lowercase single words
MODE_ORDER = {"block": 0, "gate": 1, "remind": 2}  # most enforced first
POLARITIES = ("forbid", "require")
NEVER = re.compile(r"\b(never(?!\s+mind\b)|must not|mustn'?t)", re.I)  # wording that makes a rule hard
# A rule that says to leave the files alone, as opposed to "never use floats in them".
FREEZE = re.compile(
    r"\b(?:never|not|don'?t|mustn'?t)\s+(?:to\s+)?(?:edit|change|touch|modify|write|add|delete|remove|rename|"
    r"commit|alter|update|create)\b"
    r"|\bleave\b.{0,60}\balone\b|\boff.?limits\b|\bfrozen\b|\bfreeze\b|\buntouched\b|\bhands off\b"
    r"|\bread.?only\b|\bno (?:edits|changes)\b", re.I)
ESCALATE_AFTER = 2  # violations after which a lesson that keeps being broken moves up a mode
UNTIL_KINDS = {"branch_merged", "date", "path_exists", "path_missing", "text"}

EXAMPLE = ('{"rule": "...", "why": "...", "source": {"by": "user", "words": "<their words>"}, '
           '"scope": {"paths": ["src/billing/**"]}}')


def dump(fm):
    lines = ["---"]
    for k in KEYS:
        if k in OPTIONAL and fm.get(k) is None:
            continue
        lines.append(f"{k}: {json.dumps(fm.get(k), ensure_ascii=False)}")
    for k in fm:  # keys someone added by hand are kept, after the known ones
        if k not in KEYS:
            lines.append(f"{k}: {json.dumps(fm[k], ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + render.body(fm)


def parse(text):
    """Frontmatter of a lesson file as a dict. Raises ValueError if there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("no frontmatter")
    fm = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fm
        key, sep, value = line.partition(":")
        if not sep:
            continue
        try:
            fm[key.strip()] = json.loads(value.strip())
        except ValueError:
            continue
    raise ValueError("unterminated frontmatter")


def mode_rank(fm):
    return MODE_ORDER.get(fm.get("mode"), MODE_ORDER["remind"])


def is_failure(fm):
    return (fm.get("source") or {}).get("by") == "failure"


def is_always_on(fm):
    """No path or task scope. A lesson learned from a failed command (its source, or the evidence it carries)
    and scoped to commands is not: it comes up where that command fails, not at every session start."""
    scope = fm.get("scope") or {}
    if scope.get("paths") or scope.get("tasks"):
        return False
    return not ((is_failure(fm) or fm.get("evidence")) and scope.get("commands"))


def is_freeze(fm):
    """True if the rule says to leave the files alone ("Do not change files in src/legacy/")."""
    return bool(FREEZE.search(fm.get("rule") or ""))


def checkable(fm):
    """True if the plugin can tell from an action whether it breaks the lesson: the lesson names a command
    regex, or a target with a polarity, or paths and the rule is to leave them alone (a rule like "never use
    floats in src/billing/" is about what is written there: it needs a target). Only such a lesson is ever
    blocked; any other caps at gate."""
    scope = fm.get("scope") or {}
    return bool(scope.get("commands") or (fm.get("target") and fm.get("polarity"))
                or (scope.get("paths") and is_freeze(fm)))


def states_never(rule, words):
    """True if the rule or the person's words say "never" or "must not"."""
    return bool(NEVER.search(f"{rule or ''} {words or ''}"))


def hardest_mode(fm):
    """The mode a lesson that keeps being broken (or is stated with "never") rises to: block if it can be
    checked, else gate."""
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
        problems.append('missing why: say why the rule exists, e.g. "why": "Float rounding broke invoice totals."')

    source = _source(data.get("source"), problems)
    scope = _scope(data.get("scope"), problems)
    until = _until(data.get("until"), problems)
    anchors = data.get("anchors") or []
    if not (isinstance(anchors, list) and all(isinstance(a, str) for a in anchors)):
        problems.append('anchors must be a list of paths, e.g. "anchors": ["src/billing/fees.js"]')
    evidence = _evidence(failure, source, scope, problems)
    target, polarity = _target(data.get("target"), data.get("polarity"), problems)
    if problems:
        raise Invalid(problems)

    fm = {
        "id": lesson_id,
        "status": "active",
        "mode": "remind",
        "rule": rule,
        "why": why,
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
    if states_never(rule, source["words"]):
        fm["mode"] = hardest_mode(fm)
    return fm


def _target(target, polarity, problems):
    """The one checkable thing a rule is about (a literal text) and whether the rule forbids or requires it."""
    if target is None and polarity is None:
        return None, None
    hint = ('"target": "parseFloat", "polarity": "forbid" (the text that must not appear) or "require" '
            '(the text that must appear)')
    if not (isinstance(target, str) and target.strip()) or polarity not in POLARITIES:
        problems.append("target and polarity go together: " + hint)
        return None, None
    return target.strip(), polarity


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
    if isinstance(v, dict) and v.get("kind") in UNTIL_KINDS:
        return v
    problems.append(f'until must be text ("until the redesign is merged") or an object with kind one of '
                    f'{", ".join(sorted(UNTIL_KINDS))}')
    return None


def _fill_source(source, turn, time):
    """Fill session, time and the person's exact words from the current turn's session state."""
    out = {"by": source["by"], "time": time, "session": None, "words": source["words"]}
    if turn:
        out["session"] = turn.get("session_id")
        prompt = turn.get("prompt") or ""
        if source["by"] == "user" and prompt:
            said = source["words"].strip()
            out["words"] = said if said and said in prompt else _clip(prompt, 600)
    return out


def _clip(text, n):
    text = text.strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"
