"""The `nsit` CLI, run by Claude through Bash. Errors are actionable messages with a non-zero exit,
so Claude can fix the call in the same turn."""
import json

from . import lesson as lessonfmt
from . import redact
from .store import Store, now, root_for_cli

USAGE = """usage: nsit <command>

  nsit add <<'EOF'      record a lesson, given as one JSON object on stdin:
  {"rule": "...", "why": "...", "source": {"by": "user", "words": "..."}, "scope": {...}}
  EOF
  nsit list             show the active lessons
  nsit help             show this help

scope is {"paths": [globs]}, {"commands": [regexes]}, {"tasks": [keywords]} (any mix),
or {"always": true} for a rule that applies everywhere. Optional: "until" (an end condition).
"""


def main(argv, stdin, stdout, stderr):
    if not argv or argv[0] in ("help", "-h", "--help"):
        stdout.write(USAGE)
        return 0
    cmd, args = argv[0], argv[1:]
    store = Store(root_for_cli())
    if cmd == "add":
        return add(store, args, stdin, stdout, stderr)
    if cmd == "list":
        return list_(store, stdout)
    stderr.write(f"nsit: unknown command {cmd!r}.\n\n{USAGE}")
    return 2


def add(store, args, stdin, stdout, stderr):
    if args:
        stderr.write(f"nsit add: unexpected arguments {' '.join(args)}. The lesson goes on stdin:\n"
                     f"nsit add <<'EOF'\n{lessonfmt.EXAMPLE}\nEOF\n")
        return 2
    raw = stdin.read()
    if not raw.strip():
        stderr.write(f"nsit add: no lesson given. Send it as JSON on stdin:\nnsit add <<'EOF'\n"
                     f"{lessonfmt.EXAMPLE}\nEOF\n")
        return 2
    try:
        data = json.loads(raw)
    except ValueError as e:
        stderr.write(f"nsit add: the lesson is not valid JSON ({e}). Nothing was recorded.\n")
        return 2
    try:
        # redact the raw input, before whitespace is collapsed: a pasted .env is recognised by its lines
        data = redact.clean(data, free=lessonfmt.INPUT_FREE_TEXT)
        fm = lessonfmt.from_input(data, store.read_turn(), store.next_id(), now())
        path, fm = store.write_lesson(fm)
    except redact.SecretRefused as e:
        return _refuse(stderr, e)
    except lessonfmt.Invalid as e:
        stderr.write("nsit add: nothing was recorded. Fix this and run it again:\n"
                     + "".join(f"  - {p}\n" for p in e.problems))
        return 2
    store.append_log({"action": "add", "id": fm["id"], "session": fm["source"].get("session"),
                      "lesson": fm})
    where = ("always-on: shown at the start of every session" if lessonfmt.is_always_on(fm)
             else "shown where its scope applies")
    stdout.write(f"Recorded {fm['id']}: {fm['rule']} ({where}). File: {path.relative_to(store.root)}\n")
    return 0


def _refuse(stderr, e):
    """Say which field still looks like a secret, never what it held."""
    stderr.write(f"nsit add: nothing was recorded. {e.field!r} still looks like a secret ({', '.join(e.kinds)}). "
                 "Refer to it instead of copying it (\"the API key in .env\"), then run it again.\n")
    return 2


def list_(store, stdout):
    active = [fm for _, fm in store.lessons() if fm.get("status") == "active"]
    if not active:
        stdout.write("No active lessons.\n")
        return 0
    for fm in active:
        scope = fm.get("scope") or {}
        named = "; ".join(f"{k}: {', '.join(scope[k])}" for k in ("paths", "commands", "tasks") if scope.get(k))
        where = "; ".join(x for x in ("always-on" if lessonfmt.is_always_on(fm) else "", named) if x)
        stdout.write(f"{fm['id']} [{fm.get('mode')}] {fm['rule']} ({where})\n")
    return 0
