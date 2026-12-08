"""Failures: Bash commands that failed, kept so the next session doesn't fail the same way (ticket #13).

`.claude/nsit/failures.json` holds the most recent failures, each with its command (the part of it that ran, see
`_kept_command`) and error line (its first line that reads like an error, else its `Exit code N` line), redacted
like everything else the plugin keeps. A command that only looks (`ls` of a missing path) is not kept. It is
gitignored: raw observations of one person's sessions, not something a teammate should be told to follow. A failure
becomes a lesson only when Claude records one with `nsit add` and `"from_failure": "F-0001"`; the lesson then keeps the command and error line as evidence.

A failure is worth proposing as a lesson in three cases, and only these:
  - a similar command succeeded after it in the same session (the way that works was found);
  - the same failure happened in an earlier session (it comes back, fix or not);
  - the person corrected how a command is run (ticket #13 asks for it; that case is decided in hooks.py).
"""
import json
import re

from . import redact, scope
from .store import _locked, _write_atomic, now

FILE = "failures.json"
LOCK = "failures.lock"
MAX_KEPT = 50          # failures kept; the oldest go first
RECENT = 5             # a success is compared with this many of the session's latest unresolved failures
ERROR_MAX = 300
COMMAND_MAX = 400
RAW_MAX = 20000        # the most text looked at before redaction, so a pasted log can't slow a hook down

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_STATUS = re.compile(r"^exit code:? \d+$", re.I)
_ERRORISH = re.compile(r"error|err!|fail|fatal|not found|no such|cannot|can't|denied|missing|invalid|unknown|"
                       r"unable|refused|timed out|traceback|exception|panic", re.I)
# commands that only look at things: failing is no news (a path was missing) and succeeding is no way of doing
# what a failed command tried, so neither side is kept or compared
_LOOKING = {"cat", "ls", "head", "tail", "less", "more", "grep", "rg", "echo", "pwd", "which", "type", "find",
            "wc", "stat", "file", "diff", "tree", "printf", "test", "["}
_PM = "pm"  # what `_kind` calls the package managers, which stand in for each other
_PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "npx"}
_NESTED = {"gh", "docker", "kubectl", "aws", "gcloud", "az", "heroku", "helm"}  # programs whose subcommand has one
_FILLER = {"run", "run-script", "exec", "x", "dlx"}  # package-manager words that say nothing about what is run (see `_kind`)


def _text(error):
    return error if isinstance(error, str) else json.dumps(error) if error else ""


def _error_lines(error):
    return [l.strip() for l in _ANSI.sub("", _text(error)).splitlines() if l.strip()]


def first_error_line(error):
    """The first line of an error that reads like an error; empty if none does (a line of normal output is no
    error line) or if there is no text. A bare `Exit code N` status line is never one."""
    return next((l for l in _error_lines(error) if not _STATUS.match(l) and _ERRORISH.search(l)), "")


def _error_text(error):
    """What a failure keeps as its error: its error line, else its status line, else a plain note."""
    return first_error_line(error) or next((l for l in _error_lines(error) if _STATUS.match(l)), "Command failed")


def _looks(part):
    """True if the main part of `part` is a look-only program (`ls`, `grep`, `test`...)."""
    program = scope.main_part(part).split()[:1]
    return not program or program[0] in _LOOKING


def _only_looks_throughout(command):
    """True if every part of `command` (not counting a `cd`) is look-only. `npm test | tail` and `npm test; echo`
    end in a look-only program but are not a look: the failure is `npm test`'s."""
    parts = [p for p in scope.command_parts(command) if not re.match(r"cd(\s|$)", p)]
    return all(_looks(p) for p in parts)


def _clip(text, n):
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _squash(text):
    return " ".join(text.split())


def _kept_command(command):
    """The part of a command that ran, worked out before any whitespace is collapsed (a heredoc and the command
    after it are only told apart by their new lines), then squashed. A compound or heredoc command would
    otherwise hide the part that failed behind the files it wrote or a cut at the limit."""
    return _squash(scope.main_part(command) or command)


def _fingerprint(command, error):
    """The same failure comes back with the same command and error line, whatever numbers moved in between.
    (Not called a signature: the redactor takes a field of that name for a secret.)"""
    return _squash(command).lower() + "\n" + re.sub(r"\d+", "N", _squash(error).lower())


def _kind(command):
    """What kind of command it is: (program, arguments), from the plain words of its main part (see
    scope.command_words), not the quoted text. The package managers are one program, `_PM`, and `run`, `exec`,
    `dlx` and the like do not count as arguments: `npm run test:unit` and `pnpm test` both ask for `test`."""
    words = scope.command_words(command)
    if not words:
        return "", ()
    program = words[0].rsplit("/", 1)[-1].lower()
    if program in _PACKAGE_MANAGERS:
        return _PM, tuple(w.lower() for w in words[1:] if w.lower() not in _FILLER)[:2]
    return program, tuple(w.lower() for w in words[1:])[:2 if program in _NESTED else 1]


def _alike(a, b):
    """Two package-manager arguments that name the same thing: equal, or one inside the other (`test`, `vitest`)."""
    return a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))


def similar(failed, worked):
    """True if `worked` reads like another way of doing what `failed` tried: a different command of the same kind.
    That is the same program and subcommand (`git push origin main` after `git push`, not `git status`), or
    another package manager (`npm test` then `pnpm vitest run` or `npm run test:unit`). Words inside quotes,
    heredocs and flag values say nothing. When in doubt there is no offer."""
    if _kept_command(failed) == _kept_command(worked):
        return False
    if _looks(worked):
        return False
    (prog_a, args_a), (prog_b, args_b) = _kind(failed), _kind(worked)
    if not prog_a or prog_a != prog_b or not args_a or not args_b:
        return False
    if prog_a == _PM:
        return any(_alike(a, b) for a in args_a for b in args_b)
    return all(a == b for a, b in zip(args_a, args_b))


def _load(store):
    try:
        data = json.loads((store.dir / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in data if isinstance(e, dict) and e.get("id")] if isinstance(data, list) else []


def _save(store, entries):
    text = json.dumps(entries[-MAX_KEPT:], ensure_ascii=False, indent=1)
    redact.guard(text, FILE)
    _write_atomic(store.dir / FILE, text)


def _mutate(store, change):
    """Run `change(entries)` on the kept failures under a lock and save them if it changed them. Returns what
    `change` returns; None (and nothing saved) if what would be saved can't be made safe."""
    store.ensure()
    with _locked(store.dir / LOCK):
        entries = _load(store)
        before = json.dumps(entries, sort_keys=True)
        out = change(entries)
        if json.dumps(entries, sort_keys=True) == before:
            return out
        try:
            _save(store, entries)
        except redact.SecretRefused:
            return None
        return out


def _next_id(entries):
    top = 0
    for e in entries:
        m = re.match(r"F-(\d+)", str(e.get("id")))
        top = max(top, int(m.group(1))) if m else top
    return f"F-{top + 1:04d}"


def record(store, session, command, error):
    """Keep a failed command. Returns (entry, came_before): `came_before` is True when an earlier session had
    the same failure. A repeat inside the session counts on the same entry. None if nothing safe can be kept,
    and none for a command that only looks (`ls` of a missing path): it says nothing a lesson could keep."""
    if not session or not isinstance(command, str) or _only_looks_throughout(command):
        return None, False  # without a session there is no telling a repeat from a return in a later one
    text = _text(error)
    try:  # redact before cutting: a secret cut in half by the limits below would no longer be recognised
        fresh = redact.clean({"command": _kept_command(command)[:RAW_MAX], "error": text[:RAW_MAX],
                              "whole": _squash(command)[:RAW_MAX]},  # looked at for secrets, never kept
                             free={"command", "error", "whole"})
    except redact.SecretRefused:
        return None, False
    fresh = {"command": _clip(fresh["command"], COMMAND_MAX),
             "error": _clip(_squash(_error_text(fresh["error"])), ERROR_MAX)}
    sig = _fingerprint(fresh["command"], fresh["error"])

    def change(entries):
        same = [e for e in entries if e.get("fingerprint") == sig]
        mine = next((e for e in same if e.get("session") == session), None)
        if mine is not None:
            mine["count"] = int(mine.get("count") or 1) + 1
            return mine, False
        entry = {"id": _next_id(entries), "session": session, "time": now(), "command": fresh["command"],
                 "error": fresh["error"], "fingerprint": sig, "count": 1, "worked": None, "lesson": None}
        entries.append(entry)
        return entry, bool(same)

    out = _mutate(store, change)
    return out if out is not None else (None, False)


def get(store, failure_id):
    return next((e for e in _load(store) if e.get("id") == failure_id), None)


def latest(store, session):
    """The newest failure of the session, or None."""
    return next((e for e in reversed(_load(store)) if e.get("session") == session), None)


def pending(store, commands):
    """This session's failures that have no lesson yet and whose command one of the `commands` regexes matches
    (#67). The session is the store's own: compared by its folder name, as the CLI only knows that."""
    from .store import session_folder
    mine = store.session_dir.name
    return [e for e in _load(store)
            if session_folder(e.get("session")) == mine and not e.get("lesson")
            and scope.command_matches(commands, e.get("command") or "")]


def fixed_by(store, session, command):
    """If `command` worked where a failure of this session had not, mark that failure as fixed and return it.
    Looks at the session's latest few unresolved failures only; None if no failure is similar.
    It runs after every successful Bash command, so it first looks without the lock (writes are atomic renames)
    and only locks and saves when it finds a fix: no match means no lock, no write, no files made."""
    if not session or not isinstance(command, str):
        return None

    def fixed_failure(entries):
        mine = [e for e in entries if e.get("session") == session and not e.get("worked")][-RECENT:]
        return next((e for e in reversed(mine) if similar(e["command"], command)), None)

    if fixed_failure(_load(store)) is None:
        return None
    safe = _clip(redact.redact(_kept_command(command)[:RAW_MAX]), COMMAND_MAX)

    def change(entries):
        hit = fixed_failure(entries)  # again under the lock: another hook may have marked it in between
        if hit is not None:
            hit["worked"] = safe
        return hit

    return _mutate(store, change)


def mark_lesson(store, failure_id, lesson_id):
    def change(entries):
        for e in entries:
            if e.get("id") == failure_id:
                e["lesson"] = lesson_id
    _mutate(store, change)
