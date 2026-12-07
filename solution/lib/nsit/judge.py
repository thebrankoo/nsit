"""The background judge (ADR 0004): a cheap model reads the person's message and says whether it holds a lesson.

Phrase patterns miss lessons said in passing. UserPromptSubmit starts the judge as a detached process on the
redacted message and goes on without it; the judge writes its verdict to `.claude/nsit/.state/<session>/judge-<prompt_id>.json`
and Stop reads it when it comes to decide. A judge that is slow, failed, off or offline leaves no verdict, and
Stop then goes on the high-precision phrase patterns alone.

What is sent, where and why is in the README. In short: the message, after secret redaction and clipped, goes to
Anthropic through the person's own Claude Code (`claude -p --model haiku`, no tools, no settings, no plugins),
to be answered with one word. With it go the skipped remarks (remarks.py, ADR 0010): the person's words from the
last turns Claude skipped, redacted when kept, numbered, so the judge can answer RETURNING <n> when the message
says one of them again.

The judge command can be replaced with the environment variable NSIT_JUDGE: a shell command that gets the judge
prompt on stdin and prints LESSON, NONE or RETURNING <n>. "off" makes no model call at all. NSIT_JUDGE_TIMEOUT (seconds) is how
long a judge may run.
"""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from . import redact
from .store import Store

LESSON, NONE, RETURNING = "LESSON", "NONE", "RETURNING"
OFF = ("off", "0", "false", "no")
MESSAGE_MAX = 4000  # characters of the message the judge reads
TIMEOUT = 60.0  # seconds a judge may run before it is killed
DEFAULT_COMMAND = ["claude", "-p", "--model", "haiku", "--setting-sources", "", "--tools", "", "--no-session-persistence",
                   "--output-format", "text"]

_ASK = """You check one message a developer sent to an AI coding agent. Answer LESSON if the message contains anything worth remembering in a FUTURE session of work on this project: a decision, a team or project convention, a correction that shows how things should be done here, the reason behind a practice, a rule that holds until some event, a fact about how the project or its tools really work, or a lasting personal preference about how the agent should work. A message often mixes a one-off task with a remark in passing: judge the remark apart from the task, and answer LESSON if the remark alone is worth remembering, whatever the task around it. Answer NONE if there is no such remark and the message is only a one-off request, question, approval or status remark, even if it uses words like always, never, don't or should in a one-off sense.
"""

_MESSAGE = """
Message:
<<<
{message}
>>>
"""

PROMPT = _ASK + "Reply with exactly one word: LESSON or NONE.\n" + _MESSAGE

# With the skipped remarks (ADR 0010): what the developer said in earlier turns the agent treated as one-offs.
_EARLIER = """
Earlier in this project the developer said each of the remarks below, and each time the agent treated it as a one-off for that task:
{earlier}
If the message says again what one of these earlier remarks said (the same rule, preference or instruction, in any words, even about a different task), answer RETURNING and that remark's number, for example RETURNING 2: something said twice is worth remembering. A message that only touches the same topic without saying the same thing again is not RETURNING.
Reply with exactly LESSON, NONE or RETURNING <number>.
"""

REMARK_MAX = 300  # characters of each earlier remark the judge reads

# What the detached process runs: the plugin's library on the path, then `run`, with the job on stdin.
_BOOT = "import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); from nsit.judge import run; run()"
_LIB = str(Path(__file__).resolve().parent.parent)


def is_off():
    return os.environ.get("NSIT_JUDGE", "").strip().lower() in OFF


def verdict_file(state_dir, prompt_id):
    """Where the verdict for one prompt is kept. The prompt_id is made safe to use in a file name."""
    return Path(state_dir) / ("judge-" + re.sub(r"[^A-Za-z0-9_-]", "_", str(prompt_id))[:80] + ".json")


# --- UserPromptSubmit: start the judge --------------------------------------------------------------


def build_prompt(message, earlier):
    """The judge's prompt for one (already redacted) message, with the skipped remarks' words numbered from 1
    when there are any (they were redacted when kept, and are checked again here)."""
    if not earlier:
        return PROMPT.format(message=message)
    lines = []
    for n, words in enumerate(earlier, 1):
        words = " ".join(str(words).split())
        if len(words) > REMARK_MAX:
            words = words[:REMARK_MAX].rstrip() + "…"
        lines.append(f"{n}. <<<{words}>>>")
    return _ASK + _EARLIER.format(earlier="\n".join(lines)) + _MESSAGE.format(message=message)


def start(store, prompt_id, prompt, earlier=()):
    """Start the judge on `prompt` (redacted first), detached: stdin, stdout and stderr are not the hook's, so
    the hook does not wait for it (an inherited pipe would keep the hook open until the judge ended). `earlier`
    is the skipped remarks, newest first, as (id, words): the judge's RETURNING <n> is turned back into an id.
    Returns whether a judge was started. Never raises."""
    if is_off() or not prompt_id or not isinstance(prompt, str) or not prompt.strip():
        return False
    try:
        message = redact.redact(prompt)
        redact.guard(message, "prompt")  # a message that can't be made safe is not sent
        if len(message) > MESSAGE_MAX:
            message = message[:MESSAGE_MAX].rstrip() + "…"
        earlier = [(rid, words) for rid, words in earlier if not _unsafe(words)]
        text = build_prompt(message, [words for _, words in earlier])
        store.ensure_session()
        job = json.dumps({"out": str(verdict_file(store.session_dir, prompt_id)), "root": str(store.root),
                          "prompt_id": str(prompt_id),
                          "prompt": text, "remarks": [rid for rid, _ in earlier]})
        child = subprocess.Popen([sys.executable, "-I", "-c", _BOOT, _LIB], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                                 start_new_session=True, cwd=tempfile.gettempdir())
        child.stdin.write(job.encode("utf-8"))
        child.stdin.close()
    except (OSError, redact.SecretRefused, ValueError):
        return False
    return True


def _unsafe(words):
    try:
        redact.guard(str(words), "remark")
        return False
    except redact.SecretRefused:
        return True


def verdict_files(store):
    """The verdicts kept in this session's folder, one file per prompt_id."""
    return list(store.session_dir.glob("judge-*.json")) if store.session_dir.is_dir() else []


def forget_other_turns(store, prompt_id):
    """Remove the verdicts of this session's earlier turns (the new turn's own, if it is there already, stays).
    Another session's verdicts are its own: one may still be on its way."""
    keep = verdict_file(store.session_dir, prompt_id).name if prompt_id else None
    for f in verdict_files(store):
        if f.name != keep:
            f.unlink(missing_ok=True)


# --- the detached process ---------------------------------------------------------------------------


def run():
    """The detached judge: read the job on stdin, ask the judge, keep its verdict. A judge that fails, times out
    or answers anything but LESSON, NONE or RETURNING leaves no verdict."""
    try:
        job = json.loads(sys.stdin.read())
        record = parse(_ask(job["prompt"]), job.get("remarks") or [])
        if record and not Store(job["root"]).symlinks():  # a link made while it ran: write nothing (ADR 0011)
            _write(job["out"], {"prompt_id": job["prompt_id"], **record})
    except Exception:  # never loud: the plugin works without a verdict
        pass


def parse(answer, remark_ids):
    """The verdict record for the judge's answer, or None. RETURNING <n> names the n-th remark it was shown; one
    with no number or a number it wasn't shown still says the message is worth keeping, so it counts as LESSON."""
    found = re.match(r"\W*(LESSON|NONE|RETURNING)\b(?:\W*(\d+))?", answer or "", re.I)
    if not found:
        return None
    word = found.group(1).upper()
    if word != RETURNING:
        return {"verdict": word}
    n = int(found.group(2)) if found.group(2) else 0
    if 1 <= n <= len(remark_ids):
        return {"verdict": RETURNING, "remark": remark_ids[n - 1]}
    return {"verdict": LESSON}


def _ask(prompt):
    """The judge's answer text, or None if it failed or took too long."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_PLUGIN_DIRS"}
    env.update(NSIT_JUDGING="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    command = os.environ.get("NSIT_JUDGE", "").strip()
    try:
        timeout = float(os.environ.get("NSIT_JUDGE_TIMEOUT") or TIMEOUT)
    except ValueError:
        timeout = TIMEOUT
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as answered:
        given.write(prompt.encode("utf-8"))
        given.seek(0)
        try:
            proc = subprocess.Popen(command or DEFAULT_COMMAND, shell=bool(command), stdin=given, stdout=answered,
                                    stderr=subprocess.DEVNULL, env=env, cwd=tempfile.gettempdir(),
                                    start_new_session=True)  # its own group: a timeout kills what it started too
        except OSError:
            return None
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            return None
        if code != 0:
            return None
        answered.seek(0)
        return answered.read(2000).decode("utf-8", "replace")


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        proc.kill()
    proc.wait()


def _write(path, record):
    path = Path(path)  # no mkdir: if the session's folder was cleared meanwhile, the verdict is not wanted
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    tmp.replace(path)


# --- Stop: read the verdict -------------------------------------------------------------------------


def _record(store, turn):
    prompt_id = (turn or {}).get("prompt_id")
    if not prompt_id:
        return None
    try:
        record = json.loads(verdict_file(store.session_dir, prompt_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or record.get("prompt_id") != str(prompt_id):
        return None
    return record if record.get("verdict") in (LESSON, NONE, RETURNING) else None


def verdict(store, turn):
    """LESSON or NONE for this turn's message, or None if there is no verdict (yet). A returning remark is
    a LESSON here: whatever else it is, it is worth keeping (`returning` says which remark it repeats)."""
    record = _record(store, turn)
    if record is None:
        return None
    return LESSON if record["verdict"] == RETURNING else record["verdict"]


def returning(store, turn):
    """The id of the skipped remark this turn's message says again, or None."""
    record = _record(store, turn)
    if record and record["verdict"] == RETURNING and isinstance(record.get("remark"), str):
        return record["remark"]
    return None


def is_likely_lesson(store, turn):
    """Whether this turn's message is worth keeping as a draft if nothing is recorded: the judge said LESSON; or
    a phrase pattern matched and the judge did not say NONE (a high-precision pattern outweighs a NONE)."""
    said = verdict(store, turn)
    if said == LESSON:
        return True
    if not turn.get("flagged"):
        return False
    return said != NONE or bool(turn.get("confident"))


def is_confirmed(store, turn):
    """Whether Stop may send Claude back: the judge said LESSON, or a high-precision pattern matched. A weak
    pattern alone does not, and neither does having no verdict."""
    return verdict(store, turn) == LESSON or bool(turn.get("confident"))
