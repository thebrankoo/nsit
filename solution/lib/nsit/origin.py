"""Which messages the person typed (ADR 0009). Only a typed message can teach the plugin.

Claude Code fires `UserPromptSubmit` for turns it starts itself too: a background agent reporting back, another
session's message, a message after a usage limit, a scheduled task or `/loop` run. The payload has the same keys
for all of them. `classify` looks for the answer in the places where it can be found at that moment, and the
first place that gives one wins:

  1. The payload's `source` field. Claude Code's own schema for the hook input declares it (user, sdk, system,
     loop_wakeup, schedule_wakeup, poll_event) but leaves it out of the payload today ("payloads may omit it
     while the field rolls out"). It becomes the main signal once Claude Code sends it, with no change here.
  2. A known wrapper at the very start of the prompt. Task notifications, other sessions' messages, channel
     messages and usage-limit continuations arrive in fixed wrappers. They are undocumented, so the list is
     exact and case-sensitive: a text that only looks like one is typed.
  3. A scheduled prompt of this session. A scheduled run arrives as its stored prompt, word for word, with no
     wrapper. The documented `session_crons[].prompt` of an earlier Stop lists it (cut at 1000 characters), so a
     prompt equal to one of those is a scheduled run. Only SHA-256 hashes of the prompts are kept, never text.

Why this order: the first is Claude Code's own word; the second reads only the prompt; the third needs state.
The transcript is never read for this: at `UserPromptSubmit` it has no entry for the prompt yet, and ADR 0005
keeps transcripts closed.

When in doubt it is typed. Every signal here is undocumented or incomplete (a bare `/loop`, cloud and desktop
scheduled tasks, and a `--resume` before the first Stop show no signal), and a lesson missed is worse than a
wrong source. So no answer means `None`, which is today's behaviour. Nothing here raises on odd input.
"""
import hashlib

TYPED_SOURCES = frozenset({"user", "sdk"})
NOT_TYPED_SOURCES = frozenset({"system", "loop_wakeup", "schedule_wakeup", "poll_event"})

# (start of the prompt, kind). Exact and case-sensitive.
WRAPPERS = (
    ("<task-notification>", "task-notification"),
    ("Another Claude session sent a message:", "peer"),
    ("Another Claude session sent a message while you were working:", "peer"),
    ("A peer session sent a message while you were working:", "peer"),
    ("<agent-message ", "peer"),
    ("<cross-session-message ", "peer"),
    ("<channel source=", "channel"),
    ("Activity was observed in the bound conversation", "observer-activity"),
    ("Your claude.ai usage limit has reset.", "auto-continuation"),
    ("Your claude.ai usage is available again", "auto-continuation"),
)

CRON_PROMPT_MAX = 1000  # Claude Code cuts session_crons[].prompt at this many characters


def fingerprint(text):
    """SHA-256 of `text` with all whitespace taken out, as hex."""
    return hashlib.sha256("".join(text.split()).encode("utf-8")).hexdigest()


def scheduled_prompts(session_crons):
    """What to keep of a Stop's `session_crons`: {"hashes": [...], "capped": [...]}, or None if the field is not a
    list (a Stop without it leaves what was kept). `hashes` fingerprints each stored prompt; `capped` fingerprints
    the first CRON_PROMPT_MAX characters of a prompt that long, which may have been cut. A prompt that is not a
    non-blank string is left out."""
    if not isinstance(session_crons, list):
        return None
    hashes, capped = [], []
    for cron in session_crons:
        prompt = cron.get("prompt") if isinstance(cron, dict) else None
        if not isinstance(prompt, str) or not prompt.strip():
            continue
        hashes.append(fingerprint(prompt))
        if len(prompt) >= CRON_PROMPT_MAX:
            capped.append(fingerprint(prompt[:CRON_PROMPT_MAX]))
    return {"hashes": sorted(set(hashes)), "capped": sorted(set(capped))}


def classify(prompt, source, scheduled):
    """None if the message is typed, else (kind, signal): what kind of message Claude Code started and which
    signal decided it ("source", "wrapper" or "session_crons"). `source` is the payload's field, `scheduled` what
    `scheduled_prompts` kept for this session (or None)."""
    if isinstance(source, str):  # anything else, or a string not on the lists, gives no answer
        if source in TYPED_SOURCES:
            return None
        if source in NOT_TYPED_SOURCES:
            return source, "source"
    if not isinstance(prompt, str):
        return None
    start = prompt.lstrip()
    for wrapper, kind in WRAPPERS:
        if start.startswith(wrapper):
            return kind, "wrapper"
    if isinstance(scheduled, dict) and prompt.strip():
        if fingerprint(prompt) in (scheduled.get("hashes") or []):
            return "scheduled", "session_crons"
        if len(prompt) >= CRON_PROMPT_MAX and fingerprint(prompt[:CRON_PROMPT_MAX]) in (scheduled.get("capped") or []):
            return "scheduled", "session_crons"
    return None
