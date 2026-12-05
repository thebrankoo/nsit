"""The `nsit` CLI, run by Claude through Bash. Errors are actionable messages with a non-zero exit,
so Claude can fix the call in the same turn."""
import json

from . import drafts, ending, failures
from . import lesson as lessonfmt
from . import redact
from .store import Store, now, root_for_cli

USAGE = """usage: nsit <command>

  nsit add <<'EOF'      record a lesson, given as one JSON object on stdin:
  {"rule": "...", "why": "...", "source": {"by": "user", "words": "..."}, "scope": {...}}
  EOF
  nsit skip --reason "..."
                        the person's last message was not a lesson (a one-off request): say so, silently
  nsit discard <id>     drop a draft (D-0001) that is not worth keeping
  nsit end <id> --because "..."
                        end a lesson (L-0001) whose end condition has come true: it is archived with the reason
  nsit list             show the active lessons and the drafts
  nsit help             show this help

scope is {"paths": [globs]}, {"commands": [regexes]}, {"tasks": [keywords]} (any mix),
or {"always": true} for a rule that applies everywhere. Optional: "until" (an end condition: {"kind": "branch_merged", "branch": "..."}, {"kind": "date", "date": "YYYY-MM-DD"}, {"kind": "path_exists", "path": "..."}, {"kind": "path_missing", "path": "..."} or plain text for one only you can judge, which you end with nsit end), "from_draft" (the id of the draft this lesson completes), "from_failure" (the id of the failed command it was learned from: source {"by": "failure"} needs it, and scope.commands).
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
    if cmd == "skip":
        return skip(store, args, stderr)
    if cmd == "end":
        return end(store, args, stdout, stderr)
    if cmd == "discard":
        return discard(store, args, stdout, stderr)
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
        from_draft = data.pop("from_draft", None) if isinstance(data, dict) else None
        from_failure = data.pop("from_failure", None) if isinstance(data, dict) else None
        failure = None
        if from_failure is not None:
            failure = failures.get(store, from_failure) if isinstance(from_failure, str) else None
            if failure is None:
                stderr.write(f"nsit add: nothing was recorded. There is no failure {from_failure!r}: use the id "
                             f"the plugin gave when it offered the failure (F-0001), or leave out "
                             f"\"from_failure\".\n")
                return 2
        if from_draft is not None and not (isinstance(from_draft, str) and drafts.find(store, from_draft)):
            stderr.write(f"nsit add: nothing was recorded. There is no draft {from_draft!r}: leave out "
                         f"\"from_draft\", or use an id from the drafts list (`nsit list`).\n")
            return 2
        fm = lessonfmt.from_input(data, store.read_turn(), store.next_id(), now(), failure)
        ending.on_add(store, fm)
        path, fm = store.write_lesson(fm)
    except redact.SecretRefused as e:
        return _refuse(stderr, e)
    except lessonfmt.Invalid as e:
        stderr.write("nsit add: nothing was recorded. Fix this and run it again:\n"
                     + "".join(f"  - {p}\n" for p in e.problems))
        return 2
    store.append_log({"action": "add", "id": fm["id"], "session": fm["source"].get("session"),
                      "lesson": fm})
    if failure:
        failures.mark_lesson(store, failure["id"], fm["id"])
    if from_draft:  # completes an earlier remark: says nothing about the one flagged in this turn
        drafts.remove(store, from_draft)
        store.append_log({"action": "complete-draft", "draft": from_draft, "id": fm["id"]})
    elif not (failure and lessonfmt.is_failure(fm)):  # a lesson learned from a command says nothing about the remark
        _settle_turn(store, "add", fm["id"])
    where = ("always-on: shown at the start of every session" if lessonfmt.is_always_on(fm)
             else "shown where its scope applies")
    stdout.write(f"Recorded {fm['id']}: {fm['rule']} ({where}). File: {path.relative_to(store.root)}\n")
    return 0


def _option(args, flag):
    """The value of `--flag "value"` or `--flag=value` when it is all of `args` (after any leading ids), else None."""
    if len(args) == 2 and args[0] == flag:
        return args[1]
    if len(args) == 1 and args[0].startswith(flag + "="):
        return args[0][len(flag) + 1:]
    return None


def skip(store, args, stderr):
    """The person's last message held no lesson. Silent on success: Claude's final message to the person
    must not turn into a remark about the plugin."""
    reason = _option(args, "--reason")
    if not (reason or "").strip():
        stderr.write('nsit skip: say why, in a few words: nsit skip --reason "a one-off request for this task"\n')
        return 2
    turn = store.read_turn() or {}
    try:
        store.append_log({"action": "skip", "session": turn.get("session_id"), "reason": " ".join(reason.split())})
    except redact.SecretRefused:
        store.append_log({"action": "skip", "session": turn.get("session_id"), "reason": "(withheld)"})
    _settle_turn(store, "skip")
    return 0


def end(store, args, stdout, stderr):
    """Claude ends a lesson whose condition has come true (the one kind the plugin cannot check: `text`)."""
    usage = 'nsit end: give one lesson id and why it ended, e.g. nsit end L-0001 --because "the redesign shipped"\n'
    reason = _option(args[1:], "--because") if args else None
    if not (reason or "").strip():
        stderr.write(usage)
        return 2
    found = next(((p, fm) for p, fm in store.lessons() if fm.get("id") == args[0] and fm.get("status") == "active"), None)
    if found is None:
        stderr.write(f"nsit end: there is no active lesson {args[0]!r}. `nsit list` shows the active lessons.\n")
        return 2
    path, fm = found
    try:
        store.end_lesson(path, fm, reason, "claude")
    except redact.SecretRefused as e:
        return _refuse(stderr, e, "nsit end")
    stdout.write(f"Ended {fm['id']}: {fm['rule']} It is archived and will not be shown again.\n")
    return 0


def _settle_turn(store, how, lesson_id=None):
    """The flagged turn was dealt with. If its remark had already been saved as a draft (PreCompact does that
    mid-turn), the draft goes: it is recorded, or it was not a lesson."""
    own = drafts.of_turn(store)  # before mark_recorded: of_turn only answers for an unrecorded turn
    store.mark_recorded(how)
    if own and drafts.remove(store, own["id"]):
        store.append_log({"action": "complete-draft" if lesson_id else "discard-draft", "id": own["id"],
                          **({"lesson": lesson_id} if lesson_id else {})})


def discard(store, args, stdout, stderr):
    if len(args) != 1:
        stderr.write("nsit discard: give the id of one draft, e.g. nsit discard D-0001 (`nsit list` shows them)\n")
        return 2
    if not drafts.remove(store, args[0]):
        stderr.write(f"nsit discard: there is no draft {args[0]!r}. `nsit list` shows the drafts.\n")
        return 2
    store.append_log({"action": "discard-draft", "id": args[0]})
    stdout.write(f"Discarded {args[0]}.\n")
    return 0


def _refuse(stderr, e, who="nsit add"):
    """Say which field still looks like a secret, never what it held."""
    stderr.write(f"{who}: nothing was recorded. {e.field!r} still looks like a secret ({', '.join(e.kinds)}). "
                 "Refer to it instead of copying it (\"the API key in .env\"), then run it again.\n")
    return 2


def list_(store, stdout):
    active = [fm for _, fm in store.lessons() if fm.get("status") == "active"]
    pending = [fm for _, fm in drafts.all_drafts(store)]
    if not active:
        stdout.write("No active lessons.\n")
    for fm in active:
        scope = fm.get("scope") or {}
        named = "; ".join(f"{k}: {', '.join(scope[k])}" for k in ("paths", "commands", "tasks") if scope.get(k))
        where = "; ".join(x for x in ("always-on" if lessonfmt.is_always_on(fm) else "", named) if x)
        stdout.write(f"{fm['id']} [{fm.get('mode')}] {fm['rule']} ({where})\n")
    if pending:
        stdout.write("Drafts (remarks that looked like lessons and were never recorded):\n")
        for fm in pending:
            stdout.write(f"{fm['id']} \"{fm.get('words')}\"\n")
    return 0
