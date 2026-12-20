"""The `nsit` CLI, run by Claude through Bash. Errors are actionable messages with a non-zero exit,
so Claude can fix the call in the same turn."""
import json
import os

from . import conflicts, drafts, ending, failures, ids, instructions, judge, lifts
from . import lesson as lessonfmt
from . import redact, remarks, render
from .store import Store, now, root_for_cli

USAGE = """usage: nsit <command>

  nsit add <<'EOF'      record a lesson, given as one JSON object on stdin:
  {"rule": "...", "why": "...", "source": {"by": "user", "words": "..."}, "scope": {...}}
  EOF
                        if it may conflict with or repeat an active lesson it is refused, listing them: run it
                        again with --supersedes <id> (replace it, repeatable), --update <id> (rewrite it with
                        this) or --distinct (keep both)
  nsit skip --reason "..."
                        the person's last message was not a lesson (a one-off request): say so, silently
  nsit discard <id>     drop a draft (D-0001) that is not worth keeping
  nsit end <id> --because "..."
                        end a lesson (L-0001) whose end condition has come true: it is archived with the reason.
                        Run by Claude, it ends only a remind lesson: a gate or block lesson only the person lifts
  nsit list             show the active lessons, the stale and unreadable ones, the drafts, and the
                        last 10 ended or superseded ones (newest first, with the reason)
  nsit fix-instructions
                        list the lines of CLAUDE.md and .claude/rules/ that a lesson contradicts, that name a path
                        that moved, or that repeat another line. It changes nothing: you fix each line in place with
                        the Edit tool (the person approves it). Lessons are never added to those files
  nsit help             show this help

scope is {"paths": [globs]}, {"commands": [regexes]}, {"tasks": [keywords]} (any mix),
or {"always": true} for a rule that applies everywhere. Optional: "until" (an end condition: {"kind": "branch_merged", "branch": "..."}, {"kind": "date", "date": "YYYY-MM-DD"}, {"kind": "path_exists", "path": "..."}, {"kind": "path_missing", "path": "..."} or plain text for one only you can judge, which you end with nsit end), "from_draft" (the id of the draft this lesson completes), "from_failure" (the id of the failed command it was learned from: source {"by": "failure"} needs it, and scope.commands; you may leave it out when exactly one failed command of this session matches scope.commands).
"target" (the one thing the rule is about: a literal text such as "--no-verify" lets the plugin check actions against it) and "polarity" ("forbid" or "require") go together.
Limits (a longer one is refused, nothing is written): rule 300 characters, why 600, until 200, target 80, source.by 40; at most 20 paths, 10 commands and 20 anchors, each entry 200 characters. The person's words are kept to 600.
A rule the person states with "never" or "must not" starts in block mode if the plugin can check it (a command scope, a target and polarity, or paths and a rule to leave them alone), else in gate. A rule to leave the files in its paths alone ("do not change files in ...") starts in block even without "never".
"why" is the person's reason; "not stated" if they gave none (never make one up).
"""


def main(argv, stdin, stdout, stderr):
    if not argv or argv[0] in ("help", "-h", "--help"):
        stdout.write(USAGE)
        return 0
    cmd, args = argv[0], argv[1:]
    store = Store(root_for_cli())
    links = store.symlinks()
    if links:  # off (ADR 0011): nothing in the store is read or written
        stderr.write(render.store_off(links) + "\n")
        return 1
    # The turn is the session's own: SessionStart puts NSIT_SESSION in the env file Claude's Bash tool sources.
    # Unset (the person's own terminal, or the file not applied), it is the session that spoke last.
    store = store.for_session(os.environ.get("NSIT_SESSION") or store.newest_session())
    if cmd == "add":
        return add(store, args, stdin, stdout, stderr)
    if cmd == "list":
        return list_(store, stdout)
    if cmd == "fix-instructions":
        return fix_instructions(store, args, stdout, stderr)
    if cmd == "skip":
        return skip(store, args, stderr)
    if cmd == "end":
        return end(store, args, stdout, stderr)
    if cmd == "discard":
        return discard(store, args, stdout, stderr)
    stderr.write(f"nsit: unknown command {cmd!r}.\n\n{USAGE}")
    return 2


def _by_failure(data):
    source = data.get("source") if isinstance(data, dict) else None
    return isinstance(source, dict) and source.get("by") == "failure"


def _pending_failure(store, data, stderr):
    """A failure lesson sent without `from_failure` (#67): take the session's one failure that has no lesson and
    matches scope.commands. None, with the reason written, if there is not exactly one."""
    sc = data.get("scope")
    commands = [c for c in (sc.get("commands") if isinstance(sc, dict) else None) or [] if isinstance(c, str)]
    found = failures.pending(store, commands)
    if len(found) == 1:
        return found[0]
    if found:
        listing = "".join(f"  {e['id']}  {e['command']}\n" for e in found)
        stderr.write("nsit add: nothing was recorded. Several failed commands of this session match that scope. "
                     f"Name the one this lesson is about with \"from_failure\":\n{listing}")
    else:
        stderr.write("nsit add: nothing was recorded. No failed command of this session is kept for that scope "
                     "(scope.commands must match the command that failed). \"source\": {\"by\": \"user\"} is only "
                     "for words the person actually said, never for the task they gave: if they said nothing "
                     "to keep, don't record a lesson.\n")
    return None


def add(store, args, stdin, stdout, stderr):
    choice = _choice(args, stderr)
    if choice is None:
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
    if choice["kind"] in ("supersede", "update"):  # the id given must name one lesson, not one of two
        _renumber(store, stdout)
    try:
        # the id is picked and the file written under the lessons lock: two runs at once get different ids
        with store.locked():
            # redact the raw input, before whitespace is collapsed: a pasted .env is recognised by its lines
            data = redact.clean(data, free=lessonfmt.INPUT_FREE_TEXT)
            from_draft = data.pop("from_draft", None) if isinstance(data, dict) else None
            from_failure = data.pop("from_failure", None) if isinstance(data, dict) else None
            failure = None
            if from_failure is None and _by_failure(data):
                failure = _pending_failure(store, data, stderr)
                if failure is None:
                    return 2
            elif from_failure is not None:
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
            given = {k for k in ("target", "polarity") if isinstance(data, dict) and k in data}
            fm = lessonfmt.from_input(data, store.read_turn(), store.next_id(), now(), failure)
            ending.on_add(store, fm)
            decision = _decide(store, fm, choice, stderr)
            if decision is None:
                return 2
            held = _held(decision)
            if held and choice["kind"] in ("supersede", "update"):
                for _, old in _targets(decision):  # each gate or block lesson it would change: pending (ADR 0012)
                    if old.get("mode") in PROTECTED:
                        lifts.record(store, old, choice["kind"], store.read_turn())
                stderr.write(_person_only("nsit add", *held, store, "change"))
                return 2
            if held:  # the same gate or block lesson said again: it is already there, and stays as it is
                kept = held[1]
                stdout.write(f"{kept['id']} is already recorded ({kept['mode']} mode), so nothing was changed: only the "
                             f"person can change a gate or block lesson.\n")
                _settle_sources(store, {**fm, "id": kept["id"]}, "update", failure, from_draft, stdout)
                return 0
            replaced = []
            if decision["kind"] == "update":
                old_path, old = decision["target"]
                fm = _as_update(fm, old, given)
                path, fm = store.write_lesson(fm, old_path)
            else:
                if decision["kind"] == "supersede":
                    replaced = decision["targets"]
                    fm["supersedes"] = [old["id"] for _, old in replaced]
                path, fm = store.write_lesson(fm)
    except redact.SecretRefused as e:
        return _refuse(stderr, e)
    except lessonfmt.Invalid as e:
        stderr.write("nsit add: nothing was recorded. Fix this and run it again:\n"
                     + "".join(f"  - {p}\n" for p in e.problems))
        return 2
    updated = decision["kind"] == "update"
    store.append_log({"action": "update" if updated else "add", "id": fm["id"],
                      "session": fm["source"].get("session"), "lesson": fm})
    archived = []
    for old_path, old in replaced:
        try:
            target = store.supersede_lesson(old_path, old, fm["id"])
        except redact.SecretRefused as e:  # the new lesson is kept; the old one stays active until it is cleaned
            stderr.write(f"nsit add: {fm['id']} was recorded, but {old['id']} could not be archived: its "
                         f"{e.field!r} still looks like a secret. Edit {old_path.name} to remove it, then archive it.\n")
            continue
        if target:
            archived.append((old["id"], target))
    _settle_sources(store, fm, "update" if updated else "add", failure, from_draft, stdout)
    where = ("always-on: shown at the start of every session and to every subagent" if lessonfmt.is_always_on(fm)
             else "shown where its scope applies")
    rel = path.relative_to(store.root)
    hard = {"block": " In block mode: an action that breaks it is refused every time.",
            "gate": " In gate mode: the first action in its scope is refused until it has been seen."}
    if fm["mode"] == "gate" and lessonfmt.states_never(fm["source"].get("words")):
        hard["gate"] += (" It stays at gate because the plugin can't check an action against it: it is blocked only "
                         "with a command scope, a target and polarity, or paths and a rule to leave them alone.")
    stdout.write(f"{'Updated' if updated else 'Recorded'} {fm['id']}: {fm['rule']} ({where}).{hard.get(fm['mode'], '')} "
                 f"File: {rel}\n")
    if updated and choice["kind"] == "distinct":
        stdout.write("It was the same rule in the same scope as that lesson, so --distinct was not applied.\n")
    for old_id, target in archived:
        stdout.write(f"Superseded {old_id}: moved to {target.relative_to(store.root)}\n")
    lifts.drop(store, [fm["id"]] if updated else [old_id for old_id, _ in archived])  # the person changed it (ADR 0012)
    stdout.write(instructions.pointer(store.root, [(path, fm)]))
    return 0


def _settle_sources(store, fm, how, failure, from_draft, stdout):
    """What the recorded lesson `fm` came from is dealt with: the failed command it was learned from, the draft
    it completes, or else the remark flagged in this turn."""
    if failure:
        failures.mark_lesson(store, failure["id"], fm["id"])
    if from_draft:  # completes an earlier remark: says nothing about the one flagged in this turn
        if drafts.remove(store, from_draft):
            store.append_log({"action": "complete-draft", "draft": from_draft, "id": fm["id"]})
        else:  # another session completed or discarded it a moment ago: the lesson is kept all the same
            stdout.write(f"Draft {from_draft} was already gone (another session removed it), so nothing was "
                         f"left to remove.\n")
    elif not (failure and lessonfmt.is_failure(fm)):  # a lesson learned from a command says nothing about the remark
        _settle_turn(store, how, fm["id"])


def fix_instructions(store, args, stdout, stderr):
    """Report the instruction lines to fix. Read-only: the edit is Claude's, and the person approves it."""
    if args:
        stderr.write("nsit fix-instructions: takes no arguments. It lists the lines of CLAUDE.md and "
                     ".claude/rules/ to fix; you fix them with the Edit tool.\n")
        return 2
    active = [(p, f) for p, f in store.lessons() if f.get("status") == "active"]
    stdout.write(instructions.report(store.root, active))
    return 0


def _option(args, flag):
    """The value of `--flag "value"` or `--flag=value` when `args` is exactly that, else None."""
    if len(args) == 2 and args[0] == flag:
        return args[1]
    if len(args) == 1 and args[0].startswith(flag + "="):
        return args[0][len(flag) + 1:]
    return None


KINDS = {"--supersedes": "supersede", "--update": "update", "--distinct": "distinct"}


def _choice(args, stderr):
    """What Claude decided about a possible conflict, from the arguments of `nsit add`:
    {"kind": "supersede" | "update" | "distinct" | None (nothing decided), "ids": [lesson ids]}.
    None, after saying what is wrong, if the arguments make no sense (the caller exits 2)."""
    kind, ids, i = None, [], 0
    while i < len(args):
        name, eq, value = args[i].partition("=")
        i += 1
        problem = None
        if name not in KINDS:
            problem = (f"unexpected argument {name!r}. The lesson goes on stdin; the only options are "
                       f"{', '.join(KINDS)} (--supersedes and --update take a lesson id).")
        elif name == "--distinct":
            problem = "--distinct takes no value." if eq else None
        elif not eq:
            if i < len(args) and not args[i].startswith("--"):
                value, i = args[i], i + 1
            else:
                problem = f"{name} needs the id of an active lesson, e.g. {name} L-0001."
        if not problem and kind and not (kind == KINDS[name] == "supersede"):
            problem = ("give only one of --supersedes <id>, --update <id> and --distinct: they are three "
                       "different answers to the same question.")
        if not problem and name == "--update" and ids:
            problem = "--update takes one lesson id."
        if problem:
            stderr.write(f"nsit add: nothing was recorded. {problem}\n")
            return None
        kind = KINDS[name]
        if name != "--distinct":
            ids.append(value.strip())
    return {"kind": kind, "ids": ids}


def _decide(store, fm, choice, stderr):
    """Settle what `nsit add` does with the validated lesson `fm`: {"kind": "add"}, {"kind": "supersede",
    "targets": [(path, lesson)]} or {"kind": "update", "target": (path, lesson)}. Refuses (None, after saying
    so) when a conflict is possible and nothing was decided."""
    active = [(p, f) for p, f in store.lessons() if f.get("status") == "active"]
    by_id = {f["id"]: (p, f) for p, f in active}
    kind = choice["kind"]
    if kind in ("supersede", "update"):
        missing = [i for i in choice["ids"] if i not in by_id]
        if missing:
            have = ", ".join(by_id) or "none"
            stderr.write(f"nsit add: nothing was recorded. There is no active lesson {', '.join(missing)} to "
                         f"{'replace' if kind == 'supersede' else 'update'} (active lessons: {have}; `nsit list`).\n")
            return None
        if kind == "update":
            return {"kind": "update", "target": by_id[choice["ids"][0]]}
        return {"kind": "supersede", "targets": [by_id[i] for i in dict.fromkeys(choice["ids"])]}
    dup = conflicts.duplicate_of(active, fm)
    if dup:  # the same rule in the same scope: nothing to decide, it is the lesson again
        return {"kind": "update", "target": dup}
    found = conflicts.candidates(active, fm)
    certain = [c["lesson"]["id"] for c in found if c["certain"]]
    if kind == "distinct" and certain:  # a contradiction is never kept next to what it contradicts
        stderr.write(f"nsit add: nothing was recorded. {', '.join(certain)} contradicts this lesson for certain "
                     f"(same target, one forbids and the other requires it), so they cannot both stay. Run it "
                     f"again with --supersedes {certain[0]} (the new one replaces it) or --update {certain[0]}.\n")
        return None
    if kind == "distinct" or not found:
        return {"kind": "add"}
    first = found[0]["lesson"]["id"]
    lines = "".join(f"  - {_candidate(c)}\n" for c in found)
    stderr.write(
        "nsit add: nothing was recorded. This lesson may conflict with, or repeat, a lesson that is already active:\n"
        f"{lines}"
        "Decide which it is, then run the same command again with one of:\n"
        f"  --supersedes {first}   the new lesson replaces it: the old one moves to the archive, linked from the new one\n"
        f"  --update {first}       it is the same lesson, reworded or improved: rewrite {first} with this one\n"
        "  --distinct            they do not conflict: keep both\n"
        + ("(--supersedes can be repeated to replace several.)\n" if len(found) > 1 else ""))
    return None


def _candidate(c):
    fm = c["lesson"]
    try:
        fm = redact.clean(fm, free=lessonfmt.FREE_TEXT)
        rule = fm.get("rule") or ""
    except redact.SecretRefused:
        rule = "(withheld: it holds something that looks like a secret)"
    rule = rule if len(rule) <= 120 else rule[:119].rstrip() + "…"
    return f"{fm.get('id')} {rule} [{c['why']}]"


def _as_update(new, old, given=()):
    """The new lesson written over `old`: it keeps the old id, mode, violation count and what it replaced, and its
    target and polarity unless the input gave them (`given`; an explicit null clears one)."""
    out = {**new, "id": old["id"], "mode": old.get("mode") or new["mode"], "violations": old.get("violations") or 0,
           "supersedes": old.get("supersedes")}
    for k in ("target", "polarity"):
        if k not in given:
            out[k] = old.get(k)
    for k, v in old.items():  # anything else kept on the old lesson (hand-added keys) stays
        out.setdefault(k, v)
    return out


PROTECTED = ("gate", "block")  # modes only the person lifts or changes (ADR 0012)


def _from_claude():
    """Whether Claude runs this command: Claude Code sets CLAUDECODE=1 for the commands its Bash tool runs."""
    return os.environ.get("CLAUDECODE") == "1"


def _targets(decision):
    """Every (path, lesson) this decision would change."""
    return decision.get("targets") or ([decision["target"]] if decision.get("target") else [])


def _held(decision):
    """(path, lesson) of the first gate or block lesson this decision would change, when Claude runs it; else
    None. One is enough to refuse the whole command, whatever else it lists."""
    if not _from_claude():
        return None
    return next(((p, fm) for p, fm in _targets(decision) if fm.get("mode") in PROTECTED), None)


def _person_only(who, path, fm, store, verb):
    """Why Claude can't lift or change a gate or block lesson, and how the person can."""
    lid, rel = fm["id"], path.relative_to(store.root)
    why = "why it should end" if verb == "lift" else "what should change and why"
    return (f"{who}: {lid} is a {fm.get('mode')} lesson, and only the person can {verb} it. Nothing was changed. "
            f"Tell them {why}. They can run nsit end {lid} --because \"…\" in their own terminal, or edit or delete "
            f"{rel}. Always put the command in your reply, even when they asked for a short reply. "
            f"nsit skip is no answer: a durable remark that can't be recorded is still told to the person.\n")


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
    # the person's words stay on this machine, so saying it again is noticed (ADR 0010)
    remarks.keep(store, turn, judge.verdict(store, turn), returning=judge.returning(store, turn))
    _settle_turn(store, "skip")
    return 0


def end(store, args, stdout, stderr):
    """End a lesson whose condition has come true (the one kind the plugin cannot check: `text`). Claude may end
    a remind lesson; a gate or block lesson only the person ends, from their own terminal (ADR 0012)."""
    usage = 'nsit end: give one lesson id and why it ended, e.g. nsit end L-0001 --because "the redesign shipped"\n'
    reason = _option(args[1:], "--because") if args else None
    if not (reason or "").strip():
        stderr.write(usage)
        return 2
    _renumber(store, stdout)  # so the id names one lesson, never one of two picked by chance
    held = next(((name, keys) for _, name, keys in store.unreadable() if name == args[0]), None)
    if held:
        stderr.write(f"nsit end: {held[0]} can't be ended while {render.unreadable_keys(held[1])}: "
                     "nsit never rewrites a file it can't read. Fix the line in .claude/nsit/lessons/ by hand "
                     "(or delete the file), then run it again.\n")
        return 2
    found = next(((p, fm) for p, fm in store.lessons()
                  if fm.get("id") == args[0] and fm.get("status") in ("active", "stale")), None)
    if found is None:
        stderr.write(f"nsit end: there is no active or stale lesson {args[0]!r}. `nsit list` shows the lessons.\n")
        return 2
    path, fm = found
    claude = _from_claude()
    if claude and fm.get("mode") in PROTECTED:
        lifts.record(store, fm, "end", store.read_turn())  # the refusal is kept as a pending lift (ADR 0012)
        stderr.write(_person_only("nsit end", path, fm, store, "lift"))
        return 2
    try:
        done = store.end_lesson(path, fm, reason, "claude" if claude else "person")
    except redact.SecretRefused as e:
        return _refuse(stderr, e, "nsit end")
    lifts.drop(store, [fm["id"]])  # ended: any pending lift for it is done with (ADR 0012)
    if done is None:  # another session ended it between the lookup and the lock
        stdout.write(f"{fm['id']} was already ended by another session: nothing was changed.\n")
        return 0
    stdout.write(f"Ended {fm['id']}: {fm['rule']} It is archived and will not be shown again.\n")
    return 0


def _renumber(store, stdout):
    """Renumber duplicate lesson ids (ids.renumber) before a command looks a lesson up by id, and say what moved.
    One that fails (the lock or the log can't be written) leaves the ids as they were: the command goes on."""
    try:
        done = ids.renumber(store)
    except (OSError, redact.SecretRefused):
        return
    if done:
        stdout.write(render.renumber_report(done, store.root, prefix="") + "\n")


def _settle_turn(store, how, lesson_id=None):
    """The flagged turn was dealt with. If its remark had already been saved as a draft (PreCompact does that
    mid-turn), the draft goes: it is recorded, or it was not a lesson."""
    own = drafts.of_turn(store)  # before mark_recorded: of_turn only answers for an unrecorded turn
    turn = store.read_turn()
    store.mark_recorded(how)
    if own and drafts.remove(store, own["id"]):
        store.append_log({"action": "complete-draft" if lesson_id else "discard-draft", "id": own["id"],
                          **({"lesson": lesson_id} if lesson_id else {})})
    if lesson_id and turn:  # a skipped remark that became a lesson goes: one remark, one place (ADR 0010)
        for gone in remarks.drop_for_turn(store, turn, judge.returning(store, turn)):
            store.append_log({"action": "remark-to-lesson", "remark": gone, "lesson": lesson_id})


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


LIST_RULE, LIST_WHERE = 80, 60  # characters of a rule, and of where it applies, on one line of `nsit list`
LIST_ENDED, LIST_REASON = 10, 60  # archived lessons listed (the rest are counted), and characters of the reason


def list_(store, stdout):
    active = [fm for _, fm in store.lessons() if fm.get("status") == "active"]
    pending = [fm for _, fm in drafts.all_drafts(store)]
    if not active:
        stdout.write("No active lessons.\n")
    for fm in active:
        scope = fm.get("scope") or {}
        named = "; ".join(f"{k}: {', '.join(scope[k])}" for k in ("paths", "commands", "tasks") if scope.get(k))
        where = "; ".join(x for x in ("always-on" if lessonfmt.is_always_on(fm) else "", named) if x)
        stdout.write(f"{fm['id']} [{fm.get('mode')}] {render.clip(fm['rule'], LIST_RULE)} ({render.clip(where, LIST_WHERE)})\n")
    stale = [fm for _, fm in store.lessons() if fm.get("status") == "stale"]
    if stale:
        stdout.write("Stale (their paths are gone and git shows no rename: not applied; `nsit end <id> --because ...` ends one):\n")
        for fm in stale:
            gone = ', '.join((fm.get('stale') or {}).get('paths') or [])
            stdout.write(f"{fm['id']} {render.clip(fm['rule'], LIST_RULE)} (gone: {render.clip(gone, LIST_WHERE)})\n")
    dups = ids.find(store)
    if dups:
        stdout.write("Duplicate ids (two lessons share one; the next session start, `nsit end` or `nsit add --supersedes/--update` renumbers the later one):\n")
        for lesson_id, names in sorted(dups.items()):
            stdout.write(f"{lesson_id} {', '.join(names)}\n")
    held = store.unreadable()
    if held:
        stdout.write("Unreadable (a line can't be read or is missing: not applied, the file is left as it is; fix the line by hand):\n")
        for path, name, problems in held:
            stdout.write(f"{name} ({render.problem_keys(problems)}) {path.name}\n")
    if pending:
        stdout.write("Drafts (remarks that looked like lessons and were never recorded):\n")
        for fm in pending:
            stdout.write(f"{fm['id']} \"{render.clip(fm.get('words') or '', LIST_RULE)}\"\n")
    archived = store.archived()
    if archived:
        stdout.write("Ended (archived, newest first; they no longer apply):\n")
        shown = [fm for _, fm in archived if fm][:LIST_ENDED]
        for fm in shown:
            stdout.write(f"{_one_line(fm['id'], 20)} {_one_line(fm.get('rule'), LIST_RULE)} "
                         f"({_one_line(lessonfmt.ended_reason(fm), LIST_REASON)})\n")
        if len(archived) > len(shown):
            where = store.archive_dir.relative_to(store.root).as_posix()
            stdout.write(f"and {len(archived) - len(shown)} more in {where}/\n")
    return 0


def _one_line(value, n):
    """A value from a lesson file, on one line and cut to n characters, whatever a hand edit put there."""
    return render.clip(" ".join(str(value or "").split()), n)
