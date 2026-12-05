"""Renderer: lesson bodies, one-line lessons, the session-start digest and warning, and injected lessons."""
from . import lesson as lessonfmt

LINE_MAX = 160          # one lesson line
DIGEST_LINES = 8        # the whole session-start output, instruction and count line included
DIGEST_CHARS = 1500     # likewise

STANDING_INSTRUCTION = (
    "[nsit] When the person states a decision, convention, correction or temporary rule meant to outlast this "
    "task, or you find the working way after a failed command, record it as a lesson in the same turn with "
    "`nsit add` (exact form: the record-lesson skill). One-off requests for the current task are not lessons."
)


def body(fm):
    scope = fm.get("scope") or {}
    parts = [f"# {fm.get('id')}: {fm.get('rule')}", "",
             "## Rule", "", fm.get("rule") or "", "",
             "## Why", "", fm.get("why") or "", "",
             "## Where it came from", "", _source(fm.get("source") or {}), "",
             "## Where it applies", "", _scope(scope), "",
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


def _scope(scope):
    parts = []
    for key, label in (("paths", "Paths"), ("commands", "Commands"), ("tasks", "Tasks")):
        if scope.get(key):
            parts.append(f"{label}: " + ", ".join(f"`{x}`" for x in scope[key]))
    if lessonfmt.is_always_on({"scope": scope}):
        parts.insert(0, "Everywhere in this project (always-on, shown at every session start).")
    return "\n".join(parts)


def _until(until):
    if not until:
        return "No end condition: it applies until it is ended or replaced."
    if until.get("kind") == "text":
        return f"{until.get('text')} (the plugin can't check this itself; Claude ends the lesson when it holds)"
    detail = {k: v for k, v in until.items() if k != "kind"}
    return f"{until.get('kind')}: " + ", ".join(f"{k} {v}" for k, v in detail.items())
