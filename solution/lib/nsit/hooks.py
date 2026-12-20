"""Hook dispatcher: one entry point for every hook event, routed by `hook_event_name`.

The payload's transcript file is never opened: it holds the person's account details, and nothing the plugin
needs. What the plugin keeps comes from the prompt and the lesson Claude sends, redacted on the way in.

Prints hook output JSON or nothing. The caller (hooks/dispatch.py) swallows every error and exits 0.
"""
import json
import os
import shlex

from . import drafts, ending, enforce, failures, ids, judge, learned, lifts, origin, patterns, stale
from . import lesson as lessonfmt
from . import redact, remarks, render, scope
from .approve import is_exact_nsit
from .store import CRONS, Store, now, root_for_hook

GATED_MODES = ("gate", "block")  # a block-mode lesson that an action does not break is still shown once, like a gate one
ALWAYS_ON_WARN = 8  # more always-on lessons than this crowd every session
BIN_DIR = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "bin"))


def main(stdin, stdout):
    try:
        payload = json.loads(stdin.read())
    except ValueError:
        return
    if not isinstance(payload, dict) or os.environ.get("NSIT_JUDGING"):  # a judge's own `claude -p` is not a session
        return
    handler = HANDLERS.get(payload.get("hook_event_name"))
    root = root_for_hook(payload)
    if handler is None or root is None:
        return
    store = Store(root, payload.get("session_id"))
    links = store.symlinks()
    if links:  # off for this run (ADR 0011): only session start speaks, and it touches nothing
        if handler is session_start:
            stdout.write(json.dumps(_context("SessionStart", render.store_off(links))))
        return
    out = handler(payload, store)
    if isinstance(out, str):  # PreCompact: plain text is the instruction itself
        stdout.write(out)
    elif out:
        stdout.write(json.dumps(out))


def _context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _agent(payload):
    """The subagent a hook payload comes from, or None for the main agent."""
    agent_id = payload.get("agent_id")
    return agent_id if isinstance(agent_id, str) and agent_id else None


def _ranked(store, matches, lessons=None):
    """The active lessons for which `matches(fm)` holds, most enforced first. `lessons` is a list a hook already
    loaded with store.lessons(): the steps of one hook share it so the files are read once. Only share it between
    steps with no lesson write in between; without it, the lessons are read now."""
    source = store.lessons() if lessons is None else lessons
    return sorted(((p, fm) for p, fm in source if fm.get("status") == "active" and matches(fm)),
                  key=lambda item: (lessonfmt.mode_rank(item[1]), str(item[1].get("id"))))


def _inject(event, kind, payload, store, matches, lessons=None):
    """Bring up the active lessons for which `matches(fm)` holds: those this agent has not seen yet, most
    enforced first, at most INJECT_MAX. Say nothing if there are none."""
    ranked = _ranked(store, matches, lessons)
    shown = store.show_once(_agent(payload), ranked, render.INJECT_MAX)
    return _context(event, render.injection(kind, shown)) if shown else None


def _inject_for_message(payload, store, prompt, lessons=None):
    """What a message brings up: the lessons for its task, and the always-on lessons this agent was not told yet
    or was told differently (another session recorded, updated or escalated one since the session started).
    One list, so the cap holds for both: at most INJECT_MAX in all, most enforced first."""
    ranked = _ranked(store, lambda fm: _is_active_always_on(fm)
                     or scope.task_matches((fm.get("scope") or {}).get("tasks") or [], prompt), lessons)
    shown = store.show_once(_agent(payload), ranked, render.INJECT_MAX)
    parts = [render.injection(kind, group) for kind, group in
             (("always", [fm for fm in shown if lessonfmt.is_always_on(fm)]),
              ("tasks", [fm for fm in shown if not lessonfmt.is_always_on(fm)])) if group]
    return _context("UserPromptSubmit", "\n".join(parts)) if parts else None


def session_start(payload, store):
    # Only this session's folder is cleared: another session open in the same project keeps its own.
    # Compaction happens mid-session: keep the current turn so a lesson recorded right after it still gets
    # the person's words. Every other start (startup, resume, clear) drops the folder.
    drafts.flush(store)  # a flagged remark whose turn never reached Stop must not die with the folder
    if payload.get("source") == "compact":
        store.empty_session(keep=("turn.json", CRONS, *(f.name for f in judge.verdict_files(store))))
    else:
        store.delete_session()
    store.ensure()
    try:  # housekeeping: the rest of session start still comes if it fails
        _sweep(store)
    except Exception:
        pass
    _write_env_file(payload.get("session_id"))
    try:  # first: everything after it looks lessons up by id
        renumbered = ids.renumber(store)
    except Exception:  # the lessons apply as they are; the rest of session start still comes (as _stale_report)
        renumbered = []
    ended = ending.check(store)  # before the digest is built: an ended lesson is never shown again
    always_on, skipped = [], []
    for path, fm in store.lessons():
        try:
            fm = store.scrub(path, fm)
        except redact.SecretRefused as e:
            skipped.append(f"{fm.get('id')} ({e.field})")
            continue
        store.rerender(path, fm)
        if _is_active_always_on(fm):
            always_on.append(fm)
    store.mark_shown(None, always_on)  # told now: a message later shows only what is new or changed since
    text = render.session_start(always_on)
    if skipped:
        text += ("\n[nsit] Left out because a field looks like a secret: " + ", ".join(skipped)
                 + ". Tell the person to remove the secret from the lesson file by hand.")
    if renumbered:
        text += "\n" + render.renumber_report(renumbered, store.root)
    if ended:
        text += "\n" + render.ended_report(ended)
    held_back = [(name, problems) for _, name, problems in store.unreadable()]
    if held_back:
        text += "\n" + render.unreadable_report(held_back)
    found = _stale_report(store)
    if found:
        text += "\n" + found
    try:  # a gate or block lesson the person was asked to lift (ADR 0012); no lifts if this fails
        lifted = lifts.pending(store)
    except Exception:
        lifted = []
    if lifted:
        text += "\n" + render.pending_lifts(lifted)
    pending = [fm for _, fm in drafts.all_drafts(store)]
    if pending:
        text += "\n" + render.drafts_digest(pending)
    out = _context("SessionStart", text)
    warnings = []
    if renumbered:  # the person commits the renamed files
        warnings.append(render.renumber_report(renumbered, store.root))
    if held_back:
        warnings.append(render.unreadable_warning(held_back))
    if len(always_on) > ALWAYS_ON_WARN:
        warnings.append(render.always_on_warning(len(always_on)))
    if lifted:  # the person lifts these: say so to them too
        warnings.append(render.lifts_warning(lifted))
    if warnings:
        out["systemMessage"] = "\n".join(warnings)
    return out


def session_end(payload, store):
    """The session ended (the person quit, or /clear started a new one): keep its unrecorded flagged remark as
    a draft, then delete its folder."""
    drafts.flush(store)
    store.delete_session()


def _sweep(store):
    """Delete the folders of other sessions that nothing has touched for a day (a session that crashed, or
    ended without SessionEnd), each after its pending flagged remark is kept as a draft. The files the layout
    before #40 left at the top of .state/ go the same way, at once."""
    old = store.legacy_files()
    if old:
        drafts.flush(store.legacy())
        for f in old:
            f.unlink(missing_ok=True)
    for other in store.claim_idle_sessions():  # claimed first: when starts come together, one sweeps each folder
        drafts.flush(other)
        other.delete_session()


def _is_active_always_on(fm):
    """The lessons shown in the always-on digest, at session start and to a starting subagent."""
    return fm.get("status") == "active" and lessonfmt.is_always_on(fm)


def subagent_start(payload, store):
    """A subagent starts with an empty context: give it the active always-on lessons, nothing else (no standing
    instruction, no reports, no warning). Read-only, since subagents start in parallel: nothing is written, not
    even the "shown" record, and a lesson that looks like it holds a secret is left out, not cleaned (session
    start does that). Says nothing if there are none."""
    always_on = []
    for _, fm in store.lessons():
        if not _is_active_always_on(fm):
            continue
        try:
            if redact.clean(fm, free=lessonfmt.FREE_TEXT) != fm:
                continue
        except redact.SecretRefused:
            continue
        always_on.append(fm)
    text = render.subagent_start(always_on)
    return _context("SubagentStart", text) if text else None


def _stale_report(store, session_start=True):
    """Look for lessons and instructions that name a path that moved or is gone (see stale.py) and say what was
    found. At session start every stale lesson is named; later only what changed since, and each instruction line once."""
    try:
        judge = stale.Judge(store.root)
        repaired, newly_stale, revived = stale.scan(store, judge)
        lessons = stale.stale_lessons(store) if session_start else [fm for fm, _ in newly_stale]
        lines = stale.unreported(store, stale.instruction_findings(store, judge))
    except Exception:  # a scan that fails (git missing, a file unreadable) must not take the rest of the answer with it
        return ""
    return render.stale_report(repaired, lessons, [fm for fm, _ in revived], lines)


def user_prompt_submit(payload, store):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return None
    # Only a typed message teaches (ADR 0009, signals and their order in origin.py). When in doubt it is typed:
    # a message Claude Code started on its own is told apart only by signals that are undocumented or missing,
    # so a miss costs nothing but a rare wrong source, and a false alarm would lose a real lesson. A message
    # that was not typed gets the lessons for its text and the new always-on ones, nothing else: it must not close
    # out the pending typed turn, so no flush, no new turn, no judge, no nudge, no repeated correction.
    not_typed = origin.classify(prompt, payload.get("source"), store.read_crons())
    if not_typed:
        store.record_skip(payload.get("session_id"), payload.get("prompt_id"), *not_typed)
        return _inject_for_message(payload, store, prompt)
    drafts.flush(store)  # the previous turn, if it ended without a lesson or a skip (an interrupt, say)
    judge.forget_other_turns(store, payload.get("prompt_id"))  # after the flush: it reads that turn's verdict
    lessons = store.lessons()  # read once for the steps below: the turn's task lessons, the injection, corrections
    task_ids = [fm.get("id") for _, fm in lessons if fm.get("status") == "active"
                and scope.task_matches((fm.get("scope") or {}).get("tasks") or [], prompt)]  # kept for learned paths
    matched = patterns.flag(prompt)
    turn = {"session_id": payload.get("session_id"), "prompt_id": payload.get("prompt_id"),
            "prompt": prompt, "time": now(), "flagged": matched, "confident": patterns.is_confident(matched),
            "recorded": None, "blocked": False, "drafted": False,
            "task_lessons": [i for i in task_ids if isinstance(i, str)]}
    try:
        store.write_turn(turn)
    except redact.SecretRefused:  # keep who and when, never a prompt that can't be made safe
        store.write_turn({**turn, "prompt": ""})
    earlier = [(r["id"], r["words"]) for r in remarks.all_remarks(store)]  # so a returning remark is noticed
    judge.start(store, payload.get("prompt_id"), prompt, earlier)  # detached: nothing here waits for it
    out = _inject_for_message(payload, store, prompt, lessons)
    again = _repeated_corrections(store, prompt, matched, lessons)
    if again:
        text = render.repeated(again)
        if out:
            text = out["hookSpecificOutput"]["additionalContext"] + "\n" + text
        out = _context("UserPromptSubmit", text)
    if matched:
        text = render.NUDGE
        failed = failures.latest(store, payload.get("session_id"))
        if failed and not failed.get("lesson"):  # the person may be correcting how that command is run
            text += "\n" + render.correction_note(failed)
        if out:
            text = out["hookSpecificOutput"]["additionalContext"] + "\n" + text
        out = _context("UserPromptSubmit", text)
    return out


def _repeated_corrections(store, prompt, matched, lessons):
    """The person says again what active lessons already hold: count it as a violation of each (the one it
    repeats most: a message about one thing must not push other lessons up). Returns (lesson now, escalated) pairs."""
    scored = [(enforce.repeat_score(fm, prompt, matched), p, fm) for p, fm in _ranked(store, lambda fm: True, lessons)]
    best = max((item for item in scored if item[0]), key=lambda item: item[0], default=None)
    return _count(store, [(best[1], best[2])], "correction", prompt) if best else []


def stop(payload, store):
    """Claude finished its reply. If nothing was recorded or skipped and the person's message looks like a lesson
    (the background judge said so, or a high-precision phrase pattern matched), send Claude back once; if it still
    isn't, keep the remark as a draft. A message only a weak pattern flagged, with no verdict yet, is not sent
    back (ADR 0004): it is kept as a draft if the turn ends unrecorded.

    Every Stop first keeps this session's scheduled prompts (see origin.py): a later message that is one of them
    was not typed. A turn started by a message that was not typed has no turn of its own, so its Stop finds the
    typed turn with another prompt_id and sends nothing."""
    _keep_scheduled_prompts(payload, store)
    turn = store.read_turn()
    if not turn:
        return None
    prompt_id = payload.get("prompt_id")
    if prompt_id and turn.get("prompt_id") and prompt_id != turn["prompt_id"]:
        return None  # not the turn we flagged
    again = judge.returning(store, turn)
    if again and turn.get("recorded") in (None, "skip"):
        return _returning(payload, store, turn, again)
    if turn.get("recorded") or not judge.is_likely_lesson(store, turn):
        return None
    if turn.get("drafted"):
        return None  # already kept as a draft (PreCompact did it mid-turn): don't send Claude back as well
    if payload.get("stop_hook_active") is True or turn.get("blocked"):
        drafts.flush(store)
        return None
    if not judge.is_confirmed(store, turn):
        return None
    store.update_turn(blocked=True)
    return {"decision": "block", "reason": render.SEND_BACK}


def _returning(payload, store, turn, remark_id):
    """The judge says this message says again a remark Claude skipped before (ADR 0010). Unless a lesson was
    recorded, send Claude back once, even after a skip this turn, quoting the earlier words. A skip after that
    is final; the remark keeps one more telling either way."""
    skipped = turn.get("recorded") == "skip"
    remark = remarks.keep(store, turn, judge.verdict(store, turn), returning=remark_id) if skipped else None
    remark = remark or remarks.find(store, remark_id)
    if turn.get("drafted") or payload.get("stop_hook_active") is True or turn.get("blocked") or remark is None:
        if not skipped:
            drafts.flush(store)
        return None
    store.update_turn(blocked=True)
    store.append_log({"action": "returning", "remark": remark["id"], "tellings": remarks.tellings(remark)
                      + (0 if skipped else 1)})
    return {"decision": "block", "reason": render.returning(remark, already_skipped=skipped)}


def _keep_scheduled_prompts(payload, store):
    crons = origin.scheduled_prompts(payload.get("session_crons"))
    # A Stop without the field leaves the list as it was; one without a session id has no session to keep it for.
    if crons is not None and isinstance(payload.get("session_id"), str):
        try:
            store.write_crons(crons)
        except OSError:
            pass


def pre_compact(payload, store):
    """The context is about to be summarised. Keep an unrecorded flagged remark as a draft and tell the summary
    to carry it over."""
    draft = drafts.flush(store) or drafts.of_turn(store)  # drafted earlier this turn: still carry it over
    return render.compact_instructions(draft) if draft else None


def post_tool_use(payload, store):
    """After a file change or a Bash command, count the lessons it breaks (see _violations). After a Bash command,
    bring up the lessons that cover it, once per session (see _command_lessons). After Claude reads
    or searches a path, bring up the lessons for that path. Context added here reaches
    Claude before its next tool call, so it can shape the edit that follows (the gate, #7, covers a first edit
    made without reading). After a Bash command that worked: end the lessons whose end condition a git merge,
    pull or checkout just met, and notice when it is another way of doing what an earlier command of the
    session failed at."""
    tool = payload.get("tool_name")
    if tool == "Bash":
        counted = _violations(payload, store)
        broken_ids = {fm.get("id") for fm, _ in counted}
        return _joined("PostToolUse", _violation_note(counted), _command_lessons(payload, store, broken_ids),
                       _bash_worked(payload, store))
    if tool in scope.EDIT_TOOLS:
        note = _violation_note(_violations(payload, store))
        _learn_paths(payload, store)
        return note
    hit = scope.touched(payload.get("tool_name"), payload.get("tool_input"), payload.get("cwd"), store.root)
    if hit is None:
        return None
    rel, folder = hit
    known = learned.all_learned(store)
    return _inject("PostToolUse", "paths", payload, store,
                   lambda fm: scope.path_in_scope(rel, (fm.get("scope") or {}).get("paths") or [], folder)
                   or learned.applies(known, fm, rel, folder))


def _learn_paths(payload, store):
    """A file edit went through in a turn whose message matched task lessons (the turn's task_lessons): keep the
    file as a learned path of each of them (GH-78, learned.py), so they come up on it later with no keyword. Only
    showing and gating use learned paths: never a block or a violation. Never raises."""
    try:
        turn = store.read_turn()
        ids = (turn or {}).get("task_lessons") or []
        if not ids:
            return
        if payload.get("prompt_id") and turn.get("prompt_id") and payload["prompt_id"] != turn["prompt_id"]:
            return  # not the turn that matched (same guard as stop)
        rel = scope.edit_target(payload.get("tool_name"), payload.get("tool_input"), payload.get("cwd"), store.root)
        if rel is None:
            return
        learned.record(store, [fm for _, fm in store.lessons()
                               if fm.get("status") == "active" and fm.get("id") in ids], rel)
    except Exception:  # learning is a side effect: it must never change what the edit answers
        return


def _count(store, broken, how, what):
    """Count one violation for each of the (path, lesson) pairs `broken`. Returns (lesson now, whether it
    moved up a mode) for each that was counted."""
    out = []
    for _, fm in broken:
        counted = store.record_violation(fm["id"], how, what)
        if counted:
            out.append((counted[0], counted[0].get("mode") != counted[1]))
    return out


def _joined(event, *outs):
    """One hook answer from several: their texts, one after the other."""
    texts = [o["hookSpecificOutput"]["additionalContext"] for o in outs if o]
    return _context(event, "\n".join(texts)) if texts else None


def _violation_note(counted):
    """Tell Claude which lessons the action just broke (see _violations), or None if it broke none."""
    return _context("PostToolUse", render.violations(counted)) if counted else None


def _violations(payload, store):
    """A file change or a command went through. Count it against each lesson it breaks that is not in block mode
    (a block-mode lesson refuses it before it runs). A lesson broken a second time moves up to block (see
    Store.record_violation). Returns (lesson now, whether it moved up a mode) pairs, for _violation_note."""
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    live = _ranked(store, lambda fm: fm.get("mode") != "block")
    if tool == "Bash":
        command = _command_of(payload)
        broken = enforce.violated_by_command(live, command) if command else []
        how, what = "command", command
    else:
        broken = enforce.violated_by_edit(store, live, tool, tool_input, payload.get("cwd"))
        how, what = "edit", f"{tool} {scope.edit_target(tool, tool_input, payload.get('cwd'), store.root)}"
    return _count(store, broken, how, what)


def _command_of(payload):
    """The Bash command of a hook payload, or None for the plugin's own commands, odd payloads and no command."""
    command = (payload.get("tool_input") or {}).get("command") if isinstance(payload.get("tool_input"), dict) else None
    if not isinstance(command, str) or not command.strip() or is_exact_nsit(command):
        return None
    return command


def _covering(store, command, lessons=None):
    """The active lessons whose command scope covers `command`, most enforced first."""
    return _ranked(store, lambda fm: scope.command_matches((fm.get("scope") or {}).get("commands") or [], command),
                   lessons)


def _command_lessons(payload, store, broken_ids):
    """Bring up the lessons that cover a command that ran, once per session per agent (#66). Text a hook adds
    before a command reaches Claude only after it has run (ADR 0003), so after it is as early as a reminder gets,
    and it must not wait for a failure: `npm test | tail` exits 0 whatever the tests did. A failure shows them
    again next to the error (post_tool_use_failure). The lessons in `broken_ids` were just named as broken by
    this command: they are recorded as shown without being named twice, and take none of the INJECT_MAX places."""
    command = _command_of(payload)
    if command is None:
        return None
    covering = _covering(store, command)
    named = [(p, fm) for p, fm in covering if fm.get("id") in broken_ids]
    store.show_once(_agent(payload), named, len(named))
    shown = store.show_once(_agent(payload), [(p, fm) for p, fm in covering if fm.get("id") not in broken_ids],
                            render.INJECT_MAX)
    return _context("PostToolUse", render.injection("commands", shown)) if shown else None


def _bash_worked(payload, store):
    """A Bash command worked. If it moved the work (git merge, pull, checkout), end the lessons whose end
    condition it met. If it moved files or the work (mv, git mv, merge, pull, checkout), look for lessons and
    instructions whose paths moved or are gone (stale.py). If it is another way of doing what a failed command
    of this session tried, and no lesson covers that command yet, ask Claude to record the lesson with the
    failure as evidence."""
    command = _command_of(payload)
    if command is None:
        return None
    notes = []
    if ending.moves_the_work(command):
        ended = ending.check(store)
        if ended:
            notes.append(render.ended_report(ended))
    if ending.moves_the_work(command) or stale.moves_paths(command):
        found = _stale_report(store, session_start=False)
        if found:
            notes.append(found)
    entry = failures.fixed_by(store, payload.get("session_id"), command)
    if entry is not None and not _covering(store, entry["command"]):
        notes.append(render.fixed_proposal(entry))
    return _context("PostToolUse", "\n".join(notes)) if notes else None


def post_tool_use_failure(payload, store):
    """A Bash command failed. Keep it, show the lessons that cover it next to the error (every time), and, if it
    is the same failure as in an earlier session and no lesson covers it, ask Claude to record one. The reminders
    shown count as shown, so the next matching command that works does not repeat them (#66); gate and block
    lessons are left to their refusals."""
    command = _command_of(payload)
    if command is None or payload.get("is_interrupt") is True:
        return None
    entry, came_before = failures.record(store, payload.get("session_id"), command, payload.get("error"))
    covering = _covering(store, command)[:render.INJECT_MAX]
    reminders = [(p, fm) for p, fm in covering if fm.get("mode") not in GATED_MODES]
    store.show_once(_agent(payload), reminders, len(reminders))
    shown = []
    for path, fm in covering:
        try:
            shown.append(store.scrub(path, fm))
        except redact.SecretRefused:
            continue
    if shown:
        return _context("PostToolUseFailure", render.failure_lessons(shown))
    if entry is not None and came_before and not entry.get("lesson"):
        return _context("PostToolUseFailure",
                        render.again_proposal(entry))
    return None


def pre_tool_use(payload, store):
    tool = payload.get("tool_name")
    if tool == "Bash":
        command = (payload.get("tool_input") or {}).get("command")
        if not is_exact_nsit(command):
            lessons = store.lessons()  # read once, for the block step and the gate step
            return (_moved_script(payload, store) or _block_command(payload, store, lessons)
                    or _gate_command(payload, store, lessons))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                       "permissionDecisionReason": "nsit: recording this project's lessons"}}
    lessons = store.lessons()  # read once, for the block step and the gate step
    return _block(tool, payload, store, lessons) or _gate(tool, payload, store, lessons)


def _in_block(store, lessons):
    """The active lessons in block mode."""
    return _ranked(store, lambda fm: fm.get("mode") == "block", lessons)


def _block(tool, payload, store, lessons):
    """Refuse, every time, a file change that breaks a block-mode lesson."""
    broken = enforce.violated_by_edit(store, _in_block(store, lessons), tool, payload.get("tool_input"),
                                      payload.get("cwd"))
    return _deny(render.blocked(_scrubbed(store, broken))) if broken else None


def _moved_script(payload, store):
    """Refuse, every time, a Bash command that runs a script git shows moved, naming its new path. It runs before the
    block and gate steps, so the refusal does not use up a gate. A check that fails (git missing, a timeout) lets
    the command through: it never breaks the hook."""
    command = _command_of(payload)
    if command is None:
        return None
    try:
        moved = stale.moved_scripts(store.root, payload.get("cwd"), command)
    except Exception:
        return None
    return _deny(render.moved_scripts(moved)) if moved else None


def _block_command(payload, store, lessons):
    """Refuse, every time, a Bash command that breaks a block-mode lesson."""
    command = _command_of(payload)
    broken = enforce.violated_by_command(_in_block(store, lessons), command) if command else []
    return _deny(render.blocked(_scrubbed(store, broken), command=True)) if broken else None


def _scrubbed(store, lessons):
    """The lessons cleaned of secrets; one that can't be made safe is still refused on, but not shown."""
    out = []
    for path, fm in lessons:
        try:
            out.append(store.scrub(path, fm))
        except redact.SecretRefused:
            out.append({"id": fm.get("id"), "rule": "(withheld: a field looks like a secret)", "why": ""})
    return out


def _gate_command(payload, store, lessons):
    """Refuse the first command that a gate-mode lesson covers, with the lessons as the reason; the retry is
    allowed (same rule as the gate on edits). Reminders are not gated: they come up after the first matching
    command of the session, and next to every error (#66)."""
    command = _command_of(payload)
    if command is None:
        return None
    ranked = [(p, fm) for p, fm in _covering(store, command, lessons) if fm.get("mode") in GATED_MODES]
    shown = store.show_once(_agent(payload), ranked, len(ranked))
    if not shown:
        return None
    return _deny(render.refusal(shown, command=True))


def _gate(tool, payload, store, lessons):
    """Refuse the first edit in the scope of lessons this agent has not been shown, with those lessons as the
    reason. Text a hook adds before an edit reaches Claude only after it has run (ADR 0003); a refusal arrives
    before. The refusal counts as shown, so the retry passes. Lessons already shown (after a Read, say) are not
    refused again.

    Which lessons: for an existing file, the gate-mode ones; for a new file (a Write to a path that does not
    exist yet), every active lesson of the scope, reminders included, since Claude may never have read a file
    there. Path scopes gate on their paths; a task lesson gates on its learned paths (the files edited in turns
    where its keywords matched), since a task is not known at an edit. Always-on lessons were shown at start."""
    tool_input = payload.get("tool_input")
    rel = scope.edit_target(tool, tool_input, payload.get("cwd"), store.root)
    if rel is None:
        return None
    new_file = tool == "Write" and not os.path.lexists(store.root / rel)
    known = learned.all_learned(store)
    ranked = _ranked(store, lambda fm: (new_file or fm.get("mode") in GATED_MODES)
                     and (scope.path_in_scope(rel, (fm.get("scope") or {}).get("paths") or [])
                          or learned.applies(known, fm, rel)), lessons)
    shown = store.show_once(_agent(payload), ranked, len(ranked))  # no cap: the retry has to be allowed
    if not shown:
        return None
    return _deny(render.refusal(shown))


HANDLERS = {
    "SessionStart": session_start,
    "SessionEnd": session_end,
    "SubagentStart": subagent_start,
    "UserPromptSubmit": user_prompt_submit,
    "PreToolUse": pre_tool_use,
    "PostToolUse": post_tool_use,
    "PostToolUseFailure": post_tool_use_failure,
    "Stop": stop,
    "PreCompact": pre_compact,
}


def _write_env_file(session_id):
    """Lines for the session's Bash tool, which sources CLAUDE_ENV_FILE before each command. The file is the
    session's own (~/.claude/session-env/<session_id>/, see docs/research/session-env.md), so NSIT_SESSION
    tells `nsit add` which session's turn is its own. PATH is a fallback in case Claude Code does not put the
    plugin's bin/ on the Bash PATH itself."""
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file:
        return
    lines = [f"export PATH={shlex.quote(BIN_DIR)}:\"$PATH\"\n"]
    if isinstance(session_id, str) and session_id:
        lines.append(f"export NSIT_SESSION={shlex.quote(session_id)}\n")
    try:
        with open(env_file, "a+", encoding="utf-8") as fh:
            fh.seek(0)
            have = fh.read()
            fh.write("".join(line for line in lines if line not in have))
    except OSError:
        pass
