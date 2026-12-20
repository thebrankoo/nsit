"""Violations: does an action (an edit, a command) or a message of the person go against a lesson?

The plugin only judges what it can check, so a violation is never a guess:
  - a command breaks a lesson whose command regex it matches when the lesson forbids it (lesson.forbids_command:
    "use pnpm, not npm"; "after a merge, push" is not broken by the merge), or, if the lesson has a target,
    whose target rule it breaks; a lesson learned from a failure is broken only by repeating the failed
    command (its main part, see scope.main_part), never by a variant of the command that worked;
  - an edit breaks a lesson whose path scope covers it and whose target rule it breaks, or, if the lesson has
    no target, whose rule is to leave those paths alone ("Do not change files in ...");
  - a message that says the lesson again, or complains that it was not followed, breaks it too.
A lesson with only a task or an always-on scope, and no target, is never broken by an action.

Target and polarity: `target` is a literal text. `forbid`: the change or command must not bring it in (a target
an edit keeps as context is not brought in). `require`: a command must contain it. A require is judged on
commands only: an edit shows a fragment, and a whole file is no place to demand a phrase.

The same two fields also let `nsit add` find contradictions (conflicts.py), where the target is a phrase naming
what the rule is about. A phrase that never appears in an action can't be forbidden by mistake, so such a target
is harmless here.
"""
import re

from . import lesson as lessonfmt
from . import patterns
from . import scope


def changes(tool, tool_input):
    """The (old text, new text) pairs a file change makes, or None if the tool is not a file change. A Write has
    no old text."""
    if not isinstance(tool_input, dict):
        return None
    if tool == "Edit":
        edits = [tool_input]
    elif tool == "MultiEdit":
        edits = [e for e in tool_input["edits"] if isinstance(e, dict)] if isinstance(tool_input.get("edits"), list) else []
    elif tool in ("Write", "NotebookEdit"):
        whole = tool_input.get("content" if tool == "Write" else "new_source")
        return [("", whole)] if isinstance(whole, str) else []
    else:
        return None
    return [(e["old_string"] if isinstance(e.get("old_string"), str) else "", e["new_string"])
            for e in edits if isinstance(e.get("new_string"), str)]


def _lists(fm):
    """The lesson's (path globs, command regexes)."""
    sc = fm.get("scope") or {}
    return sc.get("paths") or [], sc.get("commands") or []


def _breaks_target(fm, pairs, command):
    """Whether the (old, new) text pairs break the lesson's target rule; False when the rule can't be judged on
    them (a require is judged on a command only). A forbidden target must be brought in by the change: one
    already there is not."""
    target = fm.get("target")
    if fm.get("polarity") == "forbid":
        return any(new.count(target) > old.count(target) for old, new in pairs)
    return command and any(target not in new for _, new in pairs)


def edit_violates(fm, tool, pairs, rel):
    """True if making the changes `pairs` ((old, new) texts) to the project-relative file `rel` goes against the
    lesson."""
    paths, commands = _lists(fm)
    if paths:
        if not scope.path_in_scope(rel, paths):
            return False
    elif commands:
        return False  # a command lesson says nothing about files
    if fm.get("target") and fm.get("polarity"):
        return _breaks_target(fm, pairs, command=False)
    return bool(paths) and lessonfmt.is_freeze(fm)


def command_violates(fm, command):
    """True if running the Bash `command` goes against the lesson."""
    paths, commands = _lists(fm)
    if commands:
        if not scope.command_matches(commands, command):
            return False
    elif paths:
        return False  # a path lesson says nothing about commands
    if fm.get("target") and fm.get("polarity"):
        return _breaks_target(fm, [("", command)], command=True)
    if not commands:
        return False
    failed = (fm.get("evidence") or {}).get("command")
    if not isinstance(failed, str) or not failed.strip():
        return lessonfmt.forbids_command(fm)  # matching breaks it only if it forbids; else it just applies there
    return _squash(scope.main_part(failed)) in _parts_run(command)


def _squash(text):
    return " ".join(text.split())


def _parts_run(command):
    """The parts of a Bash `command` that run something (the `cd` parts skipped), each without its `FOO=1 sudo`
    in front and with its spaces squashed."""
    return {_squash(scope.without_prefix(p)) for p in scope.command_parts(command) if not re.match(r"cd(\s|$)", p)}


def violated_by_edit(store, lessons, tool, tool_input, cwd):
    """Of `lessons` (path, frontmatter pairs), those the file change breaks."""
    rel = scope.edit_target(tool, tool_input, cwd, store.root)
    pairs = changes(tool, tool_input)
    if rel is None or pairs is None:
        return []
    return [(p, fm) for p, fm in lessons if edit_violates(fm, tool, pairs, rel)]


def violated_by_command(lessons, command):
    """Of `lessons` (path, frontmatter pairs), those the Bash `command` breaks."""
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


def repeat_score(fm, prompt, matched):
    """How much the person's message says lesson `fm` again: the number of words it shares with the lesson, or 0
    if it does not repeat it. `matched` is the names of the phrase patterns that matched the message. A message
    that is only a complaint ("I told you") needs to share two words with the lesson; one that is not needs to
    say most of what the person said the first time. A retraction ("scratch that, ignore what I said") repeats
    nothing, whatever words it shares."""
    if patterns.is_retraction(prompt):
        return 0
    prompt_words = _words(prompt)
    said = (fm.get("source") or {}).get("words") if (fm.get("source") or {}).get("by") == "user" else ""
    own = _words(said) or _words(fm.get("rule"))
    shared = prompt_words & (own | _words(fm.get("rule")))
    if REPEAT_MARKERS & set(matched):
        return len(shared) if len(shared) >= MARKED_SHARED else 0
    said_again = prompt_words & own
    return len(said_again) if len(said_again) >= UNMARKED_SHARED and len(said_again) / len(own) >= UNMARKED_SHARE else 0
