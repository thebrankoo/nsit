"""Conflict finder: before `nsit add` keeps a lesson, which active lessons might contradict or repeat it?

Four signals, strongest first:
  - the same `target` in an overlapping scope with opposite polarity (forbid / require) is a certain conflict; with
    the same polarity it is a likely duplicate;
  - rival tools in an overlapping scope: one lesson names a tool of a group (npm / pnpm / yarn / bun) and the other
    names a different one of the same group ("use npm" against "yarn is our package manager") is a possible conflict;
  - words in common (rule and target) in an overlapping scope is a possible conflict;
  - every lesson with the very same scope is a possible conflict, whatever its words ("use pnpm" and "use
    npm" share none): Claude decides, with the candidates in front of it.
Lessons in scopes that overlap nothing are never candidates. At most MAX_CANDIDATES are reported.

An exact duplicate (the same rule in the same scope, ignoring case, spacing and a final full stop) is not a
conflict to decide on: `duplicate_of` finds it and `nsit add` turns the new lesson into an update of it.
"""
import re

from . import scope as scope_

MAX_CANDIDATES = 5
SCOPE_KEYS = ("paths", "commands", "tasks")

_STOPWORDS = frozenset(
    "a an the to of and or in on at for with without from by as is are be been was it its this that these those "
    "use using used do does dont not never no always must should shall will can only any all each every when "
    "if then than instead rather we you they i our your their so but also again".split())

# Tools that do the same job: a line naming one and a lesson naming another are about the same choice.
ALTERNATIVES = [
    {"npm", "pnpm", "yarn", "bun"},
    {"pip", "pipenv", "poetry", "uv", "conda"},
    {"jest", "vitest", "mocha", "ava"},
    {"black", "ruff", "autopep8", "yapf"},
    {"eslint", "biome"},
    {"webpack", "vite", "esbuild", "rollup", "parcel"},
    {"make", "just", "task"},
]

_TOKEN = re.compile(r"[a-z0-9]+")


# --- scopes -------------------------------------------------------------------------------------

def _lists(fm):
    scope = fm.get("scope") if isinstance(fm.get("scope"), dict) else {}
    return {k: [x for x in (scope.get(k) or []) if isinstance(x, str)] for k in SCOPE_KEYS}


def _named(lists):
    return any(lists.values())


def same_scope(a, b):
    la, lb = _lists(a), _lists(b)
    return all(sorted({scope_.scope_key(x) if k == "paths" else x.strip() for x in la[k]}) ==
               sorted({scope_.scope_key(x) if k == "paths" else x.strip() for x in lb[k]}) for k in SCOPE_KEYS)


def overlapping_scopes(a, b):
    """Could one action or message fall under both lessons? An always-on lesson overlaps everything; otherwise
    the two must share a path area, a command program or a task keyword. Over-reporting is the safe side."""
    la, lb = _lists(a), _lists(b)
    if not _named(la) or not _named(lb):
        return True
    return (any(paths_meet(x, y) for x in la["paths"] for y in lb["paths"])
            or any(_program(x) == _program(y) for x in la["commands"] for y in lb["commands"])
            or bool(set(la["tasks"]) & set(lb["tasks"])))


def _area(pattern):
    """The folder a path glob starts in; a pattern with no slash (also a root-anchored `/package.json`, which
    over-reports on the safe side) is taken to start at the root, so it meets every other path scope."""
    pattern = scope_.clean(pattern)
    return scope_.literal_dir(pattern) if "/" in pattern.rstrip("/") else ""


def paths_meet(x, y):
    if scope_.clean(x) == scope_.clean(y):
        return True
    dx, dy = _area(x), _area(y)
    return not dx or not dy or dx == dy or dx.startswith(dy + "/") or dy.startswith(dx + "/")


def _program(regex):
    m = re.search(r"[A-Za-z0-9][\w-]*", regex)
    return m.group(0).lower() if m else regex.strip()


# --- words --------------------------------------------------------------------------------------

def words(fm):
    text = f"{fm.get('rule') or ''} {fm.get('target') or ''}".lower()
    words = set()
    for w in re.findall(r"[a-z0-9]+", text):
        if w in _STOPWORDS or len(w) < 2:
            continue
        if w.endswith("ing") and len(w) - 3 >= 4:
            # installing -> install, linting -> lint; short words (thing, string, bring) keep their ending
            words.add(w[:-3])
        else:
            words.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return words


def shared_words(a, b):
    """The content words two rules have in common, if that is enough to make them a possible conflict: two
    words, or one word that is at least half of the shorter rule."""
    wa, wb = words(a), words(b)
    common = wa & wb
    if len(common) >= 2 or (common and len(common) / min(len(wa), len(wb)) >= 0.5):
        return sorted(common)
    return []


def norm(text):
    return re.sub(r"[\s.!]+$", "", " ".join((text or "").split()).casefold())


def _tokens(text):
    return set(_TOKEN.findall(text.lower()))


def _rivals(a_text, b_text):
    """The tools the two texts each name from one group of alternatives, if they chose different ones (and
    the second text does not name the first text's own choice too), else None."""
    mine, theirs = _tokens(a_text), _tokens(b_text)
    for group in ALTERNATIVES:
        a, b = mine & group, theirs & group
        if a and b and not (a & b):
            return sorted(a), sorted(b)
    return None


def _target(fm):
    return norm(fm.get("target"))


# --- the search ---------------------------------------------------------------------------------

def duplicate_of(active, new):
    """The (path, lesson) among `active` with the same rule in the same scope as `new`, or None."""
    rule = norm(new.get("rule"))
    for path, fm in active:
        if norm(fm.get("rule")) == rule and same_scope(fm, new):
            return path, fm
    return None


def candidates(active, new):
    """The active lessons `new` may conflict with: [{"path", "lesson", "certain", "why"}], the certain ones
    first, then by how much they share, at most MAX_CANDIDATES."""
    found = []
    for path, fm in active:
        overlap = overlapping_scopes(fm, new)
        same = same_scope(fm, new)
        target = _target(new)
        if target and target == _target(fm) and overlap:
            opposite = fm.get("polarity") and new.get("polarity") and fm["polarity"] != new["polarity"]
            how = (f'certain conflict: both are about "{new["target"]}", one forbids it and the other requires it'
                   if opposite else f'possible duplicate: both are about "{new["target"]}"')
            found.append({"path": path, "lesson": fm, "certain": bool(opposite), "why": how,
                          "rank": (0 if opposite else 1, 0)})
            continue
        rivals = _rivals(f"{new.get('rule') or ''} {new.get('target') or ''}",
                         f"{fm.get('rule') or ''} {fm.get('target') or ''}") if overlap else None
        common = shared_words(fm, new) if overlap else []
        if rivals:
            new_tools, old_tools = rivals
            why = f"possible conflict: names {', '.join(new_tools)} where it names {', '.join(old_tools)}"
            found.append({"path": path, "lesson": fm, "certain": False, "rank": (2, 0),
                          "why": why + ("; same scope" if same else "")})
        elif common:
            found.append({"path": path, "lesson": fm, "certain": False, "rank": (3, -len(common)),
                          "why": "possible conflict: shares " + ", ".join(common)
                                 + ("; same scope" if same else "")})
        elif same:
            found.append({"path": path, "lesson": fm, "certain": False, "rank": (4, 0),
                          "why": "possible conflict: same scope"})
    found.sort(key=lambda c: (c["rank"], c["lesson"].get("id") or ""))
    return found[:MAX_CANDIDATES]
