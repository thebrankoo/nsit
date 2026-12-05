"""The background judge (ADR 0004): a cheap model reads the person's message and says whether it holds a lesson.

Phrase patterns miss lessons said in passing. UserPromptSubmit starts the judge as a detached process on the
redacted message and goes on without it; the judge writes its verdict to `.claude/nsit/.state/judge-<prompt_id>.json`
and Stop reads it when it comes to decide. A judge that is slow, failed, off or offline leaves no verdict, and
Stop then goes on the high-precision phrase patterns alone.

What is sent, where and why is in the README. In short: the message, after secret redaction and clipped, goes to
Anthropic through the person's own Claude Code (`claude -p --model haiku`, no tools, no settings, no plugins),
to be answered with one word.

The judge command can be replaced with the environment variable NSIT_JUDGE: a shell command that gets the judge
prompt on stdin and prints LESSON or NONE. "off" makes no model call at all. NSIT_JUDGE_TIMEOUT (seconds) is how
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

LESSON, NONE = "LESSON", "NONE"
OFF = ("off", "0", "false", "no")
MESSAGE_MAX = 4000  # characters of the message the judge reads
TIMEOUT = 60.0  # seconds a judge may run before it is killed
DEFAULT_COMMAND = ["claude", "-p", "--model", "haiku", "--setting-sources", "", "--tools", "", "--no-session-persistence",
                   "--output-format", "text"]

PROMPT = """You check one message a developer sent to an AI coding agent. Answer LESSON if the message contains anything worth remembering in a FUTURE session of work on this project: a decision, a team or project convention, a correction that shows how things should be done here, the reason behind a practice, a rule that holds until some event, a fact about how the project or its tools really work, or a lasting personal preference about how the agent should work. A message often mixes a one-off task with a remark in passing: judge the remark apart from the task, and answer LESSON if the remark alone is worth remembering, whatever the task around it. Answer NONE if there is no such remark and the message is only a one-off request, question, approval or status remark, even if it uses words like always, never, don't or should in a one-off sense.
Reply with exactly one word: LESSON or NONE.

Message:
<<<
{message}
>>>
"""

# What the detached process runs: the plugin's library on the path, then `run`, with the job on stdin.
_BOOT = "import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); from nsit.judge import run; run()"
_LIB = str(Path(__file__).resolve().parent.parent)


def is_off():
    return os.environ.get("NSIT_JUDGE", "").strip().lower() in OFF


def verdict_file(state_dir, prompt_id):
    """Where the verdict for one prompt is kept. The prompt_id is made safe to use in a file name."""
    return Path(state_dir) / ("judge-" + re.sub(r"[^A-Za-z0-9_-]", "_", str(prompt_id))[:80] + ".json")


# --- UserPromptSubmit: start the judge --------------------------------------------------------------


def start(store, prompt_id, prompt):
    """Start the judge on `prompt` (redacted first), detached: stdin, stdout and stderr are not the hook's, so
    the hook does not wait for it (an inherited pipe would keep the hook open until the judge ended). Returns
    whether a judge was started. Never raises."""
    if is_off() or not prompt_id or not isinstance(prompt, str) or not prompt.strip():
        return False
    try:
        message = redact.redact(prompt)
        redact.guard(message, "prompt")  # a message that can't be made safe is not sent
        if len(message) > MESSAGE_MAX:
            message = message[:MESSAGE_MAX].rstrip() + "…"
        store.ensure()
        job = json.dumps({"out": str(verdict_file(store.state_dir, prompt_id)), "prompt_id": str(prompt_id),
                          "prompt": PROMPT.format(message=message)})
        child = subprocess.Popen([sys.executable, "-I", "-c", _BOOT, _LIB], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                                 start_new_session=True, cwd=tempfile.gettempdir())
        child.stdin.write(job.encode("utf-8"))
        child.stdin.close()
    except (OSError, redact.SecretRefused, ValueError):
        return False
    return True


def verdict_files(store):
    """The verdicts kept in .state/, one file per prompt_id."""
    return list(store.state_dir.glob("judge-*.json")) if store.state_dir.is_dir() else []


def forget_other_turns(store, prompt_id):
    """Remove the verdicts of earlier turns (the new turn's own, if it is there already, stays)."""
    keep = verdict_file(store.state_dir, prompt_id).name if prompt_id else None
    for f in verdict_files(store):
        if f.name != keep:
            f.unlink(missing_ok=True)


# --- the detached process ---------------------------------------------------------------------------


def run():
    """The detached judge: read the job on stdin, ask the judge, keep its verdict. A judge that fails, times out
    or answers anything but LESSON or NONE leaves no verdict."""
    try:
        job = json.loads(sys.stdin.read())
        answer = _ask(job["prompt"])
        found = re.match(r"\W*(LESSON|NONE)\b", answer or "", re.I)
        if found:
            _write(job["out"], {"prompt_id": job["prompt_id"], "verdict": found.group(1).upper()})
    except Exception:  # never loud: the plugin works without a verdict
        pass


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
    path = Path(path)  # no mkdir: if .state/ was cleared meanwhile (a new session), the verdict is not wanted
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    tmp.replace(path)


# --- Stop: read the verdict -------------------------------------------------------------------------


def verdict(store, turn):
    """LESSON or NONE for this turn's message, or None if there is no verdict (yet)."""
    prompt_id = (turn or {}).get("prompt_id")
    if not prompt_id:
        return None
    try:
        record = json.loads(verdict_file(store.state_dir, prompt_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or record.get("prompt_id") != str(prompt_id):
        return None
    return record.get("verdict") if record.get("verdict") in (LESSON, NONE) else None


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
