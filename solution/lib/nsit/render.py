"""Renderer: lesson bodies, one-line lessons, the session-start digest and warning, and injected lessons."""
import json

from . import lesson as lessonfmt
from . import scope as scopes

LINE_MAX = 160          # one lesson line
DIGEST_LINES = 8        # the whole session-start output, instruction and count line included
DIGEST_CHARS = 1500     # likewise

STANDING_INSTRUCTION = (
    "[nsit] When the person states a decision, convention, correction or temporary rule meant to outlast this "
    "task, or you find the working way after a failed command, record it as a lesson in the same turn with "
    "`nsit add` (exact form: the record-lesson skill). One-off requests for the current task are not lessons."
)


def body(fm):
    parts = [f"# {fm.get('id')}: {fm.get('rule')}", "",
             "## Rule", "", fm.get("rule") or "", "",
             "## Why", "", fm.get("why") or "", "",
             "## Where it came from", "", _source(fm.get("source") or {}) + _evidence(fm.get("evidence")), "",
             "## Where it applies", "", _scope(fm), "",
             "## Ends when", "", _until(fm.get("until")), ""]
    return "\n".join(parts)


def one_line(fm):
    line = f"- [{fm.get('id')}] {fm.get('rule')} Why: {fm.get('why')}"
    return line if len(line) <= LINE_MAX else line[: LINE_MAX - 1].rstrip() + "…"


INJECT_MAX = 5  # lessons in one injection

_HEADS = {
    "paths": "[nsit] Lessons for the files you are working with. Apply them to the changes you make:",
    "tasks": "[nsit] Lessons for this task. Follow them:",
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
    head = (f"[nsit block] This {what} breaks a lesson that was broken before, so it is refused every time, not "
            f"once. Do not retry it: do it the way the lesson says, or tell the person what stops you. Only the "
            f"person can lift this (by ending or editing the lesson file).")
    return "\n".join([head, *(one_line(fm) for fm in lessons)])


def violation(fm, escalated):
    """Right after an action that broke a lesson: say so, say how often, and what happens now."""
    count = fm.get("violations")
    text = f"[nsit] That action breaks lesson {fm.get('id')} (broken {count} time{'s' if count != 1 else ''}): " \
           f"{fm.get('rule')} Why: {fm.get('why')} Undo or redo it the way the lesson says."
    if escalated:
        text += (f" The lesson is now in {fm.get('mode')} mode: " +
                 ("an action like that is refused from now on." if fm.get("mode") == "block"
                  else "the first action in its scope is refused until you have seen it."))
    return text


def repeated(lessons):
    """The person said again what lessons already hold: follow them, don't record them a second time."""
    lines = [f"- [{fm.get('id')}] {fm.get('rule')} (said {fm.get('violations')} time"
             f"{'s' if fm.get('violations') != 1 else ''} after it was kept"
             + (f"; now in {fm.get('mode')} mode" if escalated else "") + ")" for fm, escalated in lessons]
    return "\n".join(["[nsit] The person is saying again what a lesson already holds. They should not have to. "
                       "Follow it now; if the message says nothing new, do not record it a second time "
                       "(`nsit skip --reason \"already a lesson\"`):", *lines])


def always_on_warning(count):
    return (f"[nsit] {count} always-on lessons are shown at the start of every session, which crowds the context. "
            f"Scope some to paths or tasks: run `nsit list` and ask Claude to narrow the ones that don't apply everywhere.")


def session_start(always_on):
    """The standing instruction, then the always-on lessons as one line each. The whole output stays within
    DIGEST_LINES lines and DIGEST_CHARS characters; lessons that don't fit become one count line."""
    if not always_on:
        return STANDING_INSTRUCTION
    head = STANDING_INSTRUCTION + " Always-on lessons for this project, follow them:"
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


def _scope(fm):
    scope = fm.get("scope") or {}
    parts = []
    for key, label in (("paths", "Paths"), ("commands", "Commands"), ("tasks", "Tasks")):
        if scope.get(key):
            parts.append(f"{label}: " + ", ".join(f"`{x}`" for x in scope[key]))
    if lessonfmt.is_always_on(fm):
        parts.insert(0, "Everywhere in this project (always-on, shown at every session start).")
    return "\n".join(parts)


def _until(until):
    if not until:
        return "No end condition: it applies until it is ended or replaced."
    if until.get("kind") == "text":
        return f"{until.get('text')} (the plugin can't check this itself; Claude ends the lesson when it holds)"
    detail = {k: v for k, v in until.items() if k != "kind"}
    return f"{until.get('kind')}: " + ", ".join(f"{k} {v}" for k, v in detail.items())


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
