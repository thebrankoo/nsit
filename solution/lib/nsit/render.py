"""Renderer: lesson bodies, one-line lessons, and the session-start digest."""

LINE_MAX = 180          # one lesson line
DIGEST_LINES = 8        # always-on lesson lines at session start, count line included
DIGEST_CHARS = 1500     # about this many characters for those lines

STANDING_INSTRUCTION = (
    "[nsit] Never Say It Twice keeps this project's lessons in .claude/nsit/lessons/. When the person states a "
    "decision, convention, correction or temporary rule meant to outlast this task, or a command fails and you "
    "find the way that works, record it as a lesson in the same turn: run `nsit add` with the lesson as JSON on "
    "stdin (the record-lesson skill has the exact form). One-off requests for the current task are not lessons."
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


def session_start(always_on):
    """The standing instruction, then the always-on lessons as one line each, capped."""
    out = [STANDING_INSTRUCTION]
    if not always_on:
        return "\n".join(out)
    out.append("Always-on lessons for this project (follow them):")
    lines = [one_line(fm) for fm in always_on]
    if len(lines) <= DIGEST_LINES and len("\n".join(lines)) <= DIGEST_CHARS:
        shown = lines
    else:  # keep room for the count line
        shown, used = [], 0
        for line in lines[: DIGEST_LINES - 1]:
            if used + len(line) + 1 > DIGEST_CHARS - LINE_MAX:
                break
            shown.append(line)
            used += len(line) + 1
    out.extend(shown)
    hidden = len(lines) - len(shown)
    if hidden:
        out.append(f"- …and {hidden} more always-on lessons: run `nsit list` to see them. Scope some of them "
                   f"to paths or tasks so they stop crowding every session.")
    return "\n".join(out)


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
    if not scope.get("paths") and not scope.get("tasks"):
        parts.insert(0, "Everywhere in this project (always-on, shown at every session start).")
    return "\n".join(parts)


def _until(until):
    if not until:
        return "No end condition: it applies until it is ended or replaced."
    if until.get("kind") == "text":
        return f"{until.get('text')} (checked by Claude, who ends it with `nsit end`)"
    detail = {k: v for k, v in until.items() if k != "kind"}
    return f"{until.get('kind')}: " + ", ".join(f"{k} {v}" for k, v in detail.items())
