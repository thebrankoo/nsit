"""Violations: does an action (an edit, a command) or a message of the person go against a lesson?

The plugin only judges what it can check, so a violation is never a guess:
  - a command breaks a lesson whose command regex it matches (and, if the lesson has a target, whose target
    rule it breaks);
  - an edit breaks a lesson whose path scope covers it and whose target rule it breaks, or, if the lesson has
    no target, whose rule is to leave those paths alone ("Do not change files in ...");
  - a message that says the lesson again, or complains that it was not followed, breaks it too.
A lesson with only a task or an always-on scope, and no target, is never broken by an action.

Target and polarity: `target` is a literal text. `forbid`: the action's new text must not contain it. `require`:
the new text must contain it. A require is only judged on a whole file (a Write) or a command, since an edit
shows a fragment.
"""
import re

from . import lesson as lessonfmt
from . import patterns, scope

# What an edit writes, per tool.
def new_text(tool, tool_input):
    """The text a file change puts in, or None if the tool is not a file change."""
    if not isinstance(tool_input, dict):
        return None
    if tool == "Edit":
        parts = [tool_input.get("new_string")]
    elif tool == "Write":
        parts = [tool_input.get("content")]
    elif tool == "MultiEdit":
        edits = tool_input.get("edits")
        parts = [e.get("new_string") for e in edits if isinstance(e, dict)] if isinstance(edits, list) else []
    elif tool == "NotebookEdit":
        parts = [tool_input.get("new_source")]
    else:
        return None
    return "\n".join(p for p in parts if isinstance(p, str))


# A rule that says to leave the files alone, as opposed to "never use floats in them".
FREEZE = re.compile(
    r"\b(?:never|not|don'?t|mustn'?t)\s+(?:to\s+)?(?:edit|change|touch|modify|write|add|delete|remove|rename|"
    r"commit|alter|update|create)\b"
    r"|\bleave\b.{0,60}\balone\b|\boff.?limits\b|\bfrozen\b|\bfreeze\b|\buntouched\b|\bhands off\b"
    r"|\bread.?only\b|\bno (?:edits|changes)\b", re.I)


def is_freeze(fm):
    words = (fm.get("source") or {}).get("words") or ""
    return bool(FREEZE.search(f"{fm.get('rule') or ''} {words}"))


def _lists(fm):
    sc = fm.get("scope") or {}
    return sc.get("paths") or [], sc.get("commands") or []


def _breaks_target(fm, text, whole):
    """Whether `text` breaks the lesson's target rule; False when the rule can't be judged on this text."""
    target, polarity = fm.get("target"), fm.get("polarity")
    if polarity == "forbid":
        return target in text
    return whole and target not in text


def edit_violates(fm, tool, text, rel):
    """True if changing the project-relative file `rel` to include `text` goes against the lesson."""
    paths, commands = _lists(fm)
    if paths:
        if not scope.path_in_scope(rel, paths):
            return False
    elif commands:
        return False  # a command lesson says nothing about files
    if fm.get("target") and fm.get("polarity"):
        return _breaks_target(fm, text, whole=tool == "Write")
    return bool(paths) and is_freeze(fm)


def command_violates(fm, command):
    """True if running the Bash `command` goes against the lesson."""
    paths, commands = _lists(fm)
    if commands:
        if not scope.command_matches(commands, command):
            return False
    elif paths:
        return False  # a path lesson says nothing about commands
    if fm.get("target") and fm.get("polarity"):
        return _breaks_target(fm, command, whole=True)
    return bool(commands)


def violated_by_edit(store, lessons, tool, tool_input, cwd):
    """Of `lessons` (path, frontmatter pairs), those the file change breaks."""
    rel = scope.edit_target(tool, tool_input, cwd, store.root)
    text = new_text(tool, tool_input)
    if rel is None or text is None:
        return []
    return [(p, fm) for p, fm in lessons if edit_violates(fm, tool, text, rel)]


def violated_by_command(lessons, command):
    return [(p, fm) for p, fm in lessons if command_violates(fm, command)]


# --- a message that repeats a lesson ---------------------------------------------------------------------------

REPEAT_MARKERS = frozenset({"repeat", "you-keep", "correction-word", "correction-open", "not-how"})
_STOP = frozenset("""the and for are but not you your our this that with from have has had was were will would
should could can its it's into over under out any all one use used using always never must need needs make
sure just also then than them they their there here when where what which who how why does did done been being
let lets please again told said say now still yet only more most some such like want wants get got""".split())
MARKED_SHARED = 2     # words shared with the lesson, when the message is a complaint or a "told you"
UNMARKED_SHARED = 3   # words shared when it is not
UNMARKED_SHARE = 0.8  # and that share of the lesson's own words


def _words(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "")):
        if len(w) < 3 or w in _STOP:
            continue
        out.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def repeats(fm, prompt, matched):
    """True if the person's message says lesson `fm` again. `matched` is the names of the phrase patterns that
    matched the message. A message that is only a complaint ("I told you") needs to share two words with the
    lesson; one that is not needs to say most of what the person said the first time."""
    prompt_words = _words(prompt)
    said = (fm.get("source") or {}).get("words") if (fm.get("source") or {}).get("by") == "user" else ""
    own = _words(said) or _words(fm.get("rule"))
    shared = prompt_words & (own | _words(fm.get("rule")))
    if REPEAT_MARKERS & set(matched):
        return len(shared) >= MARKED_SHARED
    return len(prompt_words & own) >= UNMARKED_SHARED and len(prompt_words & own) / len(own) >= UNMARKED_SHARE
