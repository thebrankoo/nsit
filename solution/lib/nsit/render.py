"""Renderer: lesson bodies, one-line lessons, the session-start digest and warning, and injected lessons."""
import json

from . import lesson as lessonfmt
from . import scope as scopes

LINE_MAX = 160          # one lesson line
DIGEST_LINES = 8        # the whole always-on output (session start or subagent start), header and count line included
DIGEST_CHARS = 1500     # likewise

STANDING_INSTRUCTION = (
    "[nsit] When the person states a decision, convention, correction or temporary rule meant to outlast this "
    "task, or you find the working way after a failed command, record it as a lesson in the same turn with "
    "`nsit add` (exact form: the record-lesson skill). One-off requests for the current task are not lessons. "
    "When a remind lesson's \"Ends when\" condition has come true, end it: `nsit end <id> --because \"<what "
    "happened>\"`. For a gate or block lesson, tell the person instead: only they can lift it."
)


def body(fm):
    parts = [f"# {fm.get('id')}: {fm.get('rule')}", "",
             "## Rule", "", fm.get("rule") or "", "",
             "## Why", "", _why(fm.get("why")), "",
             "## Where it came from", "",
             _source(fm.get("source") or {}) + _evidence(fm.get("evidence")) + _replaces(fm.get("supersedes")), "",
             "## Where it applies", "", _scope(fm), "",
             "## Ends when", "", _until(fm.get("until")), ""]
    if fm.get("stale"):
        parts += ["## Stale", "", _stale(fm["stale"]), ""]
    if fm.get("ended"):
        parts += ["## Ended", "", _ended(fm["ended"]), ""]
    return "\n".join(parts)


def _why(why):
    """The body of the `## Why` section: the reason, or that the person gave none."""
    if lessonfmt.no_reason(why):
        return "Not stated: the person gave no reason."
    return why or ""


def one_line(fm, note=""):
    """The lesson on one line. One that only Claude can end shows its condition, kept whole. `note` is a short
    remark about this moment (how often it was broken), kept whole after the lesson."""
    why = "(no reason given)" if lessonfmt.no_reason(fm.get("why")) else f"Why: {fm.get('why')}"
    line = f"- [{fm.get('id')}] {fm.get('rule')} {why}"
    until = fm.get("until") or {}
    tail = f" Ends when: {_clip(until.get('text'), 60)}" if until.get("kind") == "text" and until.get("text") else ""
    tail += f" {note}" if note else ""
    room = LINE_MAX - len(tail)
    return (line if len(line) <= room else line[: room - 1].rstrip() + "…") + tail


def _clip(text, n):
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


clip = _clip  # for the other modules that print one short line per thing


INJECT_MAX = 5  # lessons in one injection

_HEADS = {
    "paths": "[nsit] Lessons for the files you are working with. Apply them to the changes you make:",
    "tasks": "[nsit] Lessons for this task. Follow them:",
    "commands": "[nsit] Lessons for the command you just ran. Follow them from the next step on:",
    "always": "[nsit] Always-on lessons for this project, new or changed since you were told. Follow them:",
}


def injection(kind, lessons):
    """A header and one line per lesson, for the lessons that apply to the paths touched or the task asked."""
    return "\n".join([_HEADS[kind], *(one_line(fm) for fm in lessons)])


def refusal(lessons, command=False):
    """The reason a first in-scope edit (or command) is refused: the lessons, one line each, and that the
    retry is allowed."""
    head = ("[nsit gate] Lessons for the command you are about to run. Apply them, then run it again: "
            "the retry will be allowed." if command else
            "[nsit gate] Lessons for the files you are about to change. Apply them, then make the change again: "
            "the retry will be allowed.")
    return "\n".join([head, *(one_line(fm) for fm in lessons)])


# --- violations and block (ticket #8) -----------------------------------------------------------------------

def blocked(lessons, command=False):
    """The reason an action is refused every time: the lessons it breaks."""
    what = "command" if command else "change"
    head = (f"[nsit block] This {what} breaks a block-mode lesson, so it is refused every time, not "
            f"once. Do not retry it: do it the way the lesson says, or tell the person what stops you. Only the "
            f"person can lift this. If you think it should no longer apply, tell them why; Claude can't end it.")
    return "\n".join([head, *(one_line(fm) for fm in lessons)])


def _times(n):
    return f"{n} time{'s' if n != 1 else ''}"


def _more(shown, total):
    return [f"- …and {total - shown} more."] if total > shown else []


_NOW = {"block": "an action like that is refused from now on",
        "gate": "the first action in its scope is refused until you have seen it"}


def violations(counted):
    """Right after an action that broke lessons: say so, one line each (the ones that moved up a mode first, at most
    INJECT_MAX, then how many more), how often each was broken, and what a lesson that moved up now does.
    `counted` is a list of (lesson now, whether it moved up a mode)."""
    ordered = sorted(counted, key=lambda item: not item[1])  # stable: the lessons that moved up come first
    shown = ordered[:INJECT_MAX]
    lines = [one_line(fm, f"(broken {_times(fm.get('violations'))}"
                          + (f"; now in {fm.get('mode')} mode)" if escalated else ")")) for fm, escalated in shown]
    head = (f"[nsit] That action breaks {'lesson' if len(counted) == 1 else f'{len(counted)} lessons'}. "
            "Undo or redo it the way each says:")
    modes = list(dict.fromkeys(fm.get("mode") for fm, escalated in counted if escalated and fm.get("mode") in _NOW))
    if modes:
        head += " A lesson marked as moved up: " + "; ".join(f"in {m} mode, {_NOW[m]}" for m in modes) + "."
    return "\n".join([head, *lines, *_more(len(shown), len(counted))])


def repeated(lessons):
    """The person said again what lessons already hold: follow them, don't record them a second time. One line
    each, at most INJECT_MAX, then how many more."""
    shown = lessons[:INJECT_MAX]
    lines = [one_line(fm, f"(said {_times(fm.get('violations'))} after it was kept"
                          + (f"; now in {fm.get('mode')} mode)" if escalated else ")")) for fm, escalated in shown]
    return "\n".join(["[nsit] The person is saying again what a lesson already holds. They should not have to. "
                       "Follow it now; if the message says nothing new, do not record it a second time "
                       "(`nsit skip --reason \"already a lesson\"`):", *lines, *_more(len(shown), len(lessons))])


def always_on_warning(count):
    return (f"[nsit] {count} always-on lessons are shown at the start of every session and to every subagent, which crowds the context. "
            f"Scope some to paths or tasks: run `nsit list` and ask Claude to narrow the ones that don't apply everywhere.")


ALWAYS_ON_HEAD = "Always-on lessons for this project, follow them:"


def session_start(always_on):
    """The standing instruction, then the always-on lessons as one line each (see _digest)."""
    if not always_on:
        return STANDING_INSTRUCTION
    return _digest(STANDING_INSTRUCTION + " " + ALWAYS_ON_HEAD, always_on)


def subagent_start(always_on):
    """What a starting subagent gets: only the always-on lessons, one line each, with a header telling it to
    follow them (see _digest). Empty when there are none. Recording lessons stays with the main agent."""
    return _digest("[nsit] " + ALWAYS_ON_HEAD, always_on) if always_on else ""


def _digest(head, always_on):
    """`head`, then the always-on lessons as one line each. The whole output stays within DIGEST_LINES lines
    and DIGEST_CHARS characters; lessons that don't fit become one count line. Shared by every event that
    shows the always-on lessons, so the limits cannot drift apart."""
    lines = [one_line(fm) for fm in always_on]

    def fits(body):
        return 1 + len(body) <= DIGEST_LINES and len("\n".join([head, *body])) <= DIGEST_CHARS

    if fits(lines):
        return "\n".join([head, *lines])
    shown = []
    for line in lines:
        if not fits(shown + [line, _count_line(len(lines) - len(shown) - 1)]):
            break
        shown.append(line)
    return "\n".join([head, *shown, _count_line(len(lines) - len(shown))])


def _count_line(hidden):
    return (f"- …and {hidden} more always-on lessons: run `nsit list` to see them. "
            f"Scope some to paths or tasks so they stop crowding every session.")


def _source(src):
    who = {"user": "the person", "failure": "a failed command"}.get(src.get("by"), src.get("by") or "unknown")
    when = src.get("time") or "an unknown time"
    session = f" in session {src['session']}" if src.get("session") else ""
    words = src.get("words") or ""
    quote = f': "{words}"' if words else ""
    return f"Said by {who} at {when}{session}{quote}"


def _evidence(evidence):
    """What a failed command left behind, as the closing lines of the source paragraph."""
    if not evidence:
        return ""
    lines = [f"Failed: `{evidence.get('command')}`" + (f" with: {evidence['error']}" if evidence.get("error") else "")]
    if evidence.get("worked"):
        lines.append(f"Worked: `{evidence['worked']}`")
    return "\n\n" + "\n".join(lines)


def _replaces(ids):
    """The lessons this one replaced, which moved to the archive folder next to the lessons."""
    if not ids:
        return ""
    return "\n\nReplaces " + ", ".join(str(i) for i in ids) + " (kept in `archive/`, named by id)."


def _scope(fm):
    scope = fm.get("scope") or {}
    parts = []
    for key, label in (("paths", "Paths"), ("commands", "Commands"), ("tasks", "Tasks")):
        if scope.get(key):
            parts.append(f"{label}: " + ", ".join(f"`{x}`" for x in scope[key]))
    if lessonfmt.is_always_on(fm):
        parts.insert(0, "Everywhere in this project (always-on, shown at every session start and to every subagent).")
    return "\n".join(parts)


def _until(until):
    if not until:
        return "No end condition: it applies until it is ended or replaced."
    if until.get("kind") == "text":
        return (f"{until.get('text')} (the plugin can't check this itself; when it holds, Claude ends a remind "
                f"lesson and the person a gate or block one)")
    kind = until.get("kind")
    what = {"branch_merged": f"the branch `{until.get('branch')}` is merged",
            "date": f"the day {until.get('date')} has come",
            "path_exists": f"`{until.get('path')}` exists",
            "path_missing": f"`{until.get('path')}` is gone"}.get(kind, f"{kind}")
    return f"{what} (the plugin checks this itself at session start and after git merge, pull or checkout)"


def _ended(ended):
    who = {"condition": "the plugin, its end condition was met",
           "supersede": "the plugin, a newer lesson replaced it",
           "person": "the person, with `nsit end`"}.get(ended.get("by"), "Claude, with `nsit end`")
    return f"At {ended.get('time')}, by {who}: {ended.get('reason')}"


def _stale(stale):
    paths = stale.get("paths") or []
    named = ", ".join(f"`{p}`" for p in paths)
    return (f"At {stale.get('time')}: {named} {'is' if len(paths) == 1 else 'are'} gone and git shows no rename, so the "
            f"lesson is not applied. It applies again when the path is back; end it with `nsit end` if it no longer matters.")


ENDED_MAX = 5  # ended lessons named in one report


def ended_report(ended):
    """Lessons whose end condition was met since they were last checked: they are archived and no longer apply."""
    lines = [f"- [{fm.get('id')}] {_clip(fm.get('rule') or '', 80)} ({_clip(reason, 90)})" for fm, reason in ended[:ENDED_MAX]]
    if len(ended) > ENDED_MAX:
        lines.append(f"- …and {len(ended) - ENDED_MAX} more.")
    return "\n".join(["[nsit] These lessons ended because their end condition was met. They are archived and no "
                      "longer apply, so you can stop following them:", *lines])


def renumbered(done):
    """One line per lesson renumbered because another had its id (ids.renumber): [(old, new, rule, path)]."""
    return [f'{old} "{_clip(rule, 60)}" is now {new}: another lesson had the same id (a merged branch or a '
            f'copied file).' for old, new, rule, _ in done]


def renumber_report(done, root, prefix="[nsit] "):
    """What session start (and an `nsit` command that renumbered first, with no prefix) says about renumbered lessons."""
    files = ", ".join(f"`{path.relative_to(root).as_posix()}`" for *_, path in done[:REPORT_MAX])
    more = f" and {len(done) - REPORT_MAX} more" if len(done) > REPORT_MAX else ""
    return "\n".join([prefix + line for line in renumbered(done)]
                     + [f"{prefix}Commit the renamed lesson file{'s' if len(done) > 1 else ''}: {files}{more}."])


UNREADABLE, MISSING = "can't be read", "is missing"  # what is wrong with a line (lesson.py uses them)


def unreadable_keys(problems):
    """"the `scope` line can't be read and the `mode` line is missing" for [(key, kind)]."""
    named = [f"the `{k}` line {kind}" for k, kind in problems]
    return named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]


def problem_keys(problems):
    return ", ".join(k if kind == UNREADABLE else f"{k} missing" for k, kind in problems)


LINKS_MAX = 20  # symlinks named in the "nsit is off" message; a hostile repo could commit thousands


def store_off(links):
    """What session start and every `nsit` command say when the store holds a symlink (ADR 0011)."""
    named = ", ".join(f"`{link}`" for link in links[:LINKS_MAX])
    if len(links) > LINKS_MAX:
        named += f" and {len(links) - LINKS_MAX} more under `.claude/nsit/`"
    return (f"[nsit] nsit is off: {named} "
            f"{'is a symlink' if len(links) == 1 else 'are symlinks'}, and nsit never reads or writes through one. "
            "Tell the person. Do not remove the link yourself: it may be committed and shared. To fix it, the person "
            "removes the link, then starts a new session so the lessons are shown again.")


def unreadable_report(items):
    """What session start says to Claude about lessons held back because a line can't be read or is missing.
    `items` are (name, problems): the lesson's id (or file name) and [(key, kind)]. Claude cannot fix the file
    (the plugin never rewrites it), so it passes this on."""
    lines = [f"- {name}: {unreadable_keys(problems)}, so the lesson is not applied" for name, problems in items[:REPORT_MAX]]
    if len(items) > REPORT_MAX:
        lines.append(f"- …and {len(items) - REPORT_MAX} more.")
    return ("[nsit] Lessons held back because a line in the lesson file can't be read or is missing. The files are "
            "untouched. Tell the person to fix the line by hand in `.claude/nsit/lessons/`; the lesson then applies "
            "again by itself:\n" + "\n".join(lines))


def unreadable_warning(items):
    """The line the person sees at session start: they made the edit, and only they can fix it."""
    names = ", ".join(f"{name} ({problem_keys(problems)})" for name, problems in items[:REPORT_MAX])
    more = f" and {len(items) - REPORT_MAX} more" if len(items) > REPORT_MAX else ""
    return (f"[nsit] Not applied, a line can't be read or is missing: {names}{more}. Fix it in .claude/nsit/lessons/ "
            f"(the file is untouched); the lesson applies again by itself.")


REPORT_MAX = 5  # lines of one kind in a stale report


def stale_report(repaired=(), stale=(), revived=(), instructions=()):
    """What the scan for moved and deleted paths found, for Claude to pass on to the person: lessons repaired from
    git's rename history, lessons that are stale (not applied), lessons that came back, and lines of CLAUDE.md or
    .claude/rules/ that name a path that moved or is gone. Never copies an instruction line."""
    def cap(lines):
        return lines[:REPORT_MAX] + ([f"- …and {len(lines) - REPORT_MAX} more."] if len(lines) > REPORT_MAX else [])

    out = []
    if repaired:
        out += ["[nsit] Lessons repaired because git shows their paths moved (anchors and scope now point at the new "
                "path, logged in `.claude/nsit/log.jsonl`):"]
        out += cap([f"- [{fm.get('id')}] {_clip(fm.get('rule') or '', 80)} ({', '.join(f'{a} -> {b}' for a, b in moves)})"
                    for fm, moves in repaired])
    if stale:
        out += ["[nsit] Stale lessons: the paths they name are gone and git shows no rename, so they are no longer "
                "applied. Tell the person; they can restore the paths, or you end a remind lesson with "
                "`nsit end <id> --because \"<why>\"` (a gate or block one only they can end):"]
        out += cap([f"- [{fm.get('id')}] {_clip(fm.get('rule') or '', 80)} (gone: {', '.join((fm.get('stale') or {}).get('paths') or [])})"
                    for fm in stale])
    if revived:
        out += ["[nsit] Lessons that were stale and apply again because their paths are back:"]
        out += cap([f"- [{fm.get('id')}] {_clip(fm.get('rule') or '', 80)}" for fm in revived])
    if instructions:
        out += ["[nsit] Stale instructions: these lines of CLAUDE.md or .claude/rules/ name a path that moved or is "
                "gone. Tell the person and, with their go-ahead, fix the path in place (never add a second copy):"]
        out += cap([f"- {rel}:{number} `{path}` " + (f"moved to `{new}`" if new else "no longer exists (git shows no rename)")
                    for rel, number, path, new in instructions])
    return "\n".join(out)


def moved_scripts(pairs):
    """The reason a Bash command is refused: the script it runs is not there any more, and git shows it moved."""
    head = ("[nsit] This command runs a script that is not there any more, and git shows it moved. Run it by its new "
            "path (paths are from the project root):")
    return "\n".join([head, *(f"- `{old}` moved to `{new}`" for old, new in pairs),
                      "If CLAUDE.md names the old path, tell the person; do not edit it."])


# --- catching remarks (ticket #4) ----------------------------------------------------------------------

NUDGE = (
    "[nsit] The person's message may state a durable decision, correction or temporary rule. If it does, record "
    "it this turn with `nsit add` (the record-lesson skill). If it was only a request for this task, run "
    "`nsit skip --reason \"<why it is not durable>\"` and carry on without mentioning it."
)

SEND_BACK = (
    "[nsit] The person's last message looked like a durable decision, correction or temporary rule, and no "
    "lesson was recorded this turn. If it is durable, record it now with `nsit add` (the record-lesson skill). "
    "If it is not, run `nsit skip --reason \"<why it is not durable>\"` and finish your reply without "
    "mentioning this check: do not say you skipped anything or why."
)

def returning(remark, already_skipped):
    """The send-back for a returning remark (ADR 0010): the person says again what a skipped remark said."""
    told = max(1, len(remark.get("prompts") or [])) + (0 if already_skipped else 1)
    judged = " (the background check took it for a lesson even then)" if remark.get("judge") == "LESSON" else ""
    first = str(remark.get("first") or remark.get("time") or "")[:10]
    return (
        f"[nsit] The person has said this before: on {first} they said \"{remark.get('words')}\", and it was "
        f"skipped as a one-off for that task{judged}. This is telling {told}. Something the person keeps saying "
        "should outlast the task: record it now as a lesson with `nsit add` (the record-lesson skill), with a rule "
        "that holds beyond this one task. Only if it really is a one-off again, run `nsit skip --reason "
        "\"<why>\"`. Either way, finish your reply without mentioning this check."
    )


DRAFTS_SHOWN = 3  # drafts listed at session start; the rest become a count


def drafts_digest(drafts):
    """The drafts of earlier sessions as one line each (at most DRAFTS_SHOWN), for Claude to complete or drop."""
    head = ("[nsit] Drafts: remarks the person made earlier that looked like lessons and were never recorded. "
            "For each one, judge it. If it is durable, record it with `nsit add` (put \"from_draft\": \"<id>\" in the "
            "JSON). If not, run `nsit discard <id>`. Do this quietly, alongside the person's task.")
    lines = []
    for fm in drafts[:DRAFTS_SHOWN]:
        words = fm.get("words") or ""
        line = f"- [{fm.get('id')}] \"{words}\""
        lines.append(line if len(line) <= LINE_MAX else line[: LINE_MAX - 2].rstrip() + "…\"")
    if len(drafts) > DRAFTS_SHOWN:
        lines.append(f"- …and {len(drafts) - DRAFTS_SHOWN} more drafts: run `nsit list` to see them.")
    return "\n".join([head, *lines])


LIFTS_SHOWN = 5  # pending lifts named at session start; the rest become a count


def pending_lifts(items):
    """For Claude at session start: the gate or block lessons the person asked to lift (ADR 0012), each with the
    command the person runs. `items` is [(entry, fm)] from lifts.pending."""
    head = ("[nsit] The person asked to lift these gate or block lessons, and only they can. Tell them in your first "
            "reply, with the command to run in their own terminal (or they edit or delete the lesson file):")
    lines = []
    for entry, fm in items[:LIFTS_SHOWN]:
        lid = entry.get("id")
        said = f': "{_clip(entry["words"], 80)}"' if entry.get("words") else ""
        lines.append(f"- [{lid}] {_clip(fm.get('rule') or '', 80)} ({fm.get('mode')}; asked "
                     f"{(entry.get('time') or '')[:10]} to {entry.get('asked')} it{said}) "
                     f'Run: nsit end {lid} --because "…"')
    if len(items) > LIFTS_SHOWN:
        lines.append(f"- …and {len(items) - LIFTS_SHOWN} more: run `nsit list`.")
    return "\n".join([head, *lines])


def lifts_warning(items):
    """For the person (the systemMessage at session start): one line per pending lift (ADR 0012)."""
    return "\n".join(f"[nsit] {entry.get('id')} ({fm.get('mode')}) is still in force: you asked to lift it, and only "
                     f'you can. Run: nsit end {entry.get("id")} --because "…"' for entry, fm in items)


def compact_instructions(draft):
    """For the summary Claude Code writes when it compacts the context: keep the unrecorded remark."""
    return (
        "The person said the following earlier in this session. It looked like a durable decision, correction or "
        "temporary rule, and it has not been recorded as a lesson yet: it is saved as draft "
        f"{draft.get('id')}. Keep it word for word in the summary, marked as an unrecorded possible lesson:\n"
        f"\"{draft.get('words')}\"\n"
        f"Afterwards, record it with `nsit add` (with \"from_draft\": \"{draft.get('id')}\") if it is durable, "
        f"or drop it with `nsit discard {draft.get('id')}`."
    )


# --- learning from failed commands (ticket #13) --------------------------------------------------------------

def failure_lessons(lessons):
    """Next to a failing command's error: the lessons that cover the command."""
    return "\n".join(["[nsit] This command is covered by lessons. Follow them:", *(one_line(fm) for fm in lessons)])


def _hint(entry):
    return json.dumps(scopes.command_hint(entry["command"]))


def _failure_line(entry):
    error = f" with: {entry['error']}" if entry.get("error") else ""
    return f"`{entry['command']}` failed{error}"


def _how_to_record(entry):
    return (f"record it with `nsit add` (the record-lesson skill), source {{\"by\": \"failure\"}}, "
            f"\"from_failure\": \"{entry['id']}\" and a scope.commands regex for the failing command "
            f"(for example {_hint(entry)}). The failing command and its error line are kept as the lesson's evidence.")


def fixed_proposal(entry):
    """A command failed and a similar one worked: ask for a lesson, with the evidence."""
    return (f"[nsit] {_failure_line(entry)}, then `{entry['worked']}` worked. If that is how this project does "
            f"it, " + _how_to_record(entry) + " If it was a one-off, carry on and say nothing.")


def again_proposal(entry):
    """The same failure as in an earlier session: ask for a lesson even though no fix is known yet."""
    return (f"[nsit] The same failure as in an earlier session: {_failure_line(entry)}. If you find what works, "
            + _how_to_record(entry) + " If it was a one-off, carry on and say nothing.")


def correction_note(entry):
    """The person corrected something after a command failed: the failure can be the lesson's evidence."""
    return (f"[nsit] Earlier in this session {_failure_line(entry)} ({entry['id']}). If the person is correcting "
            f"how that command is run, add \"from_failure\": \"{entry['id']}\" to the lesson you record, with a "
            f"scope.commands regex for it (for example {_hint(entry)}), so the failure stays as its evidence.")
