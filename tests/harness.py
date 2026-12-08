"""Test harness: runs the plugin's two entry points as processes against a fresh temp git project.

- `Project` makes a temp git repo and runs the hook dispatcher (payload JSON on stdin) and the `nsit` CLI.
- `Session` chains calls the way Claude Code would within one session, with payload shapes taken from
  the ones the prototype logged from Claude Code 2.1.319.

Tests look only at what a user or grader could see: hook stdout, exit codes, messages, and files under
`.claude/nsit/`. Nothing here imports the plugin's internals. A few tests do import one, in a subprocess of
their own (test_approve_shell, test_lessons_read_once, test_end_conditions, test_lookonly_failures).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "solution"
HOOK = PLUGIN / "hooks" / "nsit-hook"
CLI = PLUGIN / "bin" / "nsit"
FIXED_NOW = "2026-12-05T10:00:00Z"


class Result:
    def __init__(self, proc):
        self.code = proc.returncode
        self.out = proc.stdout
        self.err = proc.stderr

    def json(self):
        return json.loads(self.out)

    def context(self):
        """The additionalContext a hook gave Claude, or None."""
        if not self.out.strip():
            return None
        return self.json().get("hookSpecificOutput", {}).get("additionalContext")

    def __repr__(self):
        return f"Result(code={self.code}, out={self.out!r}, err={self.err!r})"


class Project:
    def __init__(self, root):
        self.root = Path(root)
        # No model call in tests unless one asks for it: NSIT_JUDGE is the judge command (ADR 0004), "off" is none.
        self.env_extra = {"NSIT_NOW": FIXED_NOW, "NSIT_JUDGE": "off"}
        self.last_prompt_id = None  # of the last message any session said here: whose verdict to wait for

    @classmethod
    def make(cls, testcase):
        tmp = Path(tempfile.mkdtemp(prefix="nsit-test-")).resolve()
        testcase.addCleanup(shutil.rmtree, tmp, True)
        root = tmp / "project"
        root.mkdir()
        git = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
        subprocess.run(git + ["init", "-q"], cwd=root, check=True)
        (root / "README.md").write_text("scratch project\n")
        subprocess.run(git + ["add", "-A"], cwd=root, check=True)
        subprocess.run(git + ["commit", "-qm", "init"], cwd=root, check=True)
        return cls(root)

    # --- the two entry points -------------------------------------------------------------------

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "NSIT"))}
        env.update(self.env_extra)
        env.update(extra)
        return env

    def hook(self, payload, env=None, raw=None):
        """Run the hook dispatcher the way Claude Code does: `sh nsit-hook`, payload on stdin."""
        env = env if env is not None else self.env(CLAUDE_PROJECT_DIR=str(self.root),
                                                   CLAUDE_PLUGIN_ROOT=str(PLUGIN))
        stdin = raw if raw is not None else json.dumps(payload)
        proc = subprocess.run(["/bin/sh", str(HOOK)], input=stdin, capture_output=True, text=True,
                              cwd=self.root, env=env, timeout=20)
        return Result(proc)

    def nsit(self, *args, stdin="", cwd=None, env=None, env_file=None):
        """Run the CLI from the project folder, no CLAUDE_PROJECT_DIR. Without `env` it runs as the person in
        their own terminal; env={"CLAUDECODE": "1"} runs it the way Claude's Bash tool does (#44). An existing
        `env_file` is sourced first, as Claude's Bash tool sources the session's CLAUDE_ENV_FILE."""
        cmd = [str(CLI), *args]
        if env_file is not None and Path(env_file).exists():
            cmd = ["/bin/sh", "-c", '. "$0"; exec "$@"', str(env_file), *cmd]
        proc = subprocess.run(cmd, input=stdin, capture_output=True, text=True,
                              cwd=cwd or self.root, env=self.env(**(env or {})), timeout=20)
        return Result(proc)

    # --- what a person or grader can see --------------------------------------------------------

    @property
    def store(self):
        return self.root / ".claude" / "nsit"

    def lesson_files(self):
        d = self.store / "lessons"
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def draft_files(self):
        d = self.store / "drafts"
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def turn_file(self, session=None):
        """Where a session keeps its current turn (.state/<session>/turn.json). Without `session`: the turn
        saved last by any session, or None."""
        if session is not None:
            return self.store / ".state" / session.id / "turn.json"
        turns = sorted(self.store.glob(".state/*/turn.json"), key=lambda f: f.stat().st_mtime)
        return turns[-1] if turns else None

    def turn(self, session=None):
        """The current turn as the plugin keeps it between hooks, or None (see turn_file)."""
        f = self.turn_file(session)
        return json.loads(f.read_text()) if f is not None and f.exists() else None

    def verdict_files(self):
        """The judge's verdicts kept in the sessions' folders, one file per prompt_id."""
        return sorted(self.store.glob(".state/*/judge-*.json"))

    def wait_for_verdict(self, timeout=15):
        """The judge runs in the background: wait until it has written its verdict on the last message said.
        Returns the file, or None. Only that message's file counts: the judge of an earlier message can finish
        late and leave its own verdict after the newer message cleared the old ones."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            found = list(self.store.glob(f".state/*/judge-{self.last_prompt_id}.json"))
            if found:
                return found[0]
            time.sleep(0.05)
        return None

    def log(self):
        f = self.store / "log.jsonl"
        return [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []

    def set_mode(self, lesson_id, mode):
        """Change a lesson's mode by hand, the way a person editing the file would."""
        path = next(f for f in self.lesson_files() if f.name.startswith(lesson_id))
        text = path.read_text()
        path.write_text(re.sub(r'mode: "\w+"', f'mode: "{mode}"', text, count=1))

    def field(self, lesson_id, key):
        """One frontmatter value of a lesson file, as written (`mode`, `violations`, ...)."""
        path = next(f for f in self.lesson_files() if f.name.startswith(lesson_id))
        for line in path.read_text().splitlines():
            k, _, v = line.partition(":")
            if k == key:
                return json.loads(v)
        raise KeyError(key)

    def git_ignored(self, rel):
        r = subprocess.run(["git", "check-ignore", "-q", rel], cwd=self.root)
        return r.returncode == 0


class Session:
    """One simulated Claude Code session in a project."""

    def __init__(self, project, session_id=None):
        self.p = project
        self.id = session_id or str(uuid.uuid4())
        self.prompt_id = None
        # Claude Code keeps one env file per session (~/.claude/session-env/<session_id>/); SessionStart hooks
        # write to it and the session's Bash tool sources it before each command.
        self.env_file = self.p.root.parent / "session-env" / self.id / "sessionstart-hook-1.sh"

    def _base(self, event):
        return {"session_id": self.id, "transcript_path": f"/tmp/{self.id}.jsonl",
                "cwd": str(self.p.root), "hook_event_name": event}

    def start(self, source="startup"):
        self.env_file.parent.mkdir(parents=True, exist_ok=True)
        env = self.p.env(CLAUDE_PROJECT_DIR=str(self.p.root), CLAUDE_PLUGIN_ROOT=str(PLUGIN),
                         CLAUDE_ENV_FILE=str(self.env_file))
        return self.p.hook({**self._base("SessionStart"), "source": source}, env=env)

    def end(self, reason="prompt_input_exit"):
        """The session ends (the person quits, or /clear starts a new one)."""
        return self.p.hook({**self._base("SessionEnd"), "reason": reason})

    def subagent_start(self, agent_id=None, agent_type="Explore"):
        """A subagent is starting: the SubagentStart payload (it carries the subagent's agent_id and agent_type)."""
        return self.p.hook({**self._base("SubagentStart"), "agent_id": agent_id or "agent-" + uuid.uuid4().hex[:16],
                            "agent_type": agent_type})

    def say(self, prompt, source=None):
        """A UserPromptSubmit. `source` is the payload field Claude Code declares but does not send yet (#16);
        left out, the payload has the 7 keys the probes logged."""
        self.prompt_id = self.p.last_prompt_id = str(uuid.uuid4())
        payload = {**self._base("UserPromptSubmit"), "permission_mode": "default",
                   "prompt": prompt, "prompt_id": self.prompt_id}
        if source is not None:
            payload["source"] = source
        return self.p.hook(payload)

    def stop(self, active=False, last="Done.", session_crons=None):
        """Claude finished its reply. `active` is what Claude Code sends when the Stop was already a send-back.
        `session_crons` are the prompts of this session's scheduled tasks (the documented Stop field, as the
        prompt strings); left out, the payload has none."""
        payload = {**self._base("Stop"), "permission_mode": "default", "prompt_id": self.prompt_id,
                   "stop_hook_active": active, "last_assistant_message": last}
        if session_crons is not None:
            payload["session_crons"] = [{"id": f"c{i}", "schedule": "*/5 * * * *", "recurring": True, "prompt": p}
                                        for i, p in enumerate(session_crons)]
        return self.p.hook(payload)

    def pre_compact(self, trigger="auto"):
        return self.p.hook({**self._base("PreCompact"), "trigger": trigger, "custom_instructions": None})

    def pre_bash(self, command):
        return self.p.hook({**self._base("PreToolUse"), "permission_mode": "default",
                            "prompt_id": self.prompt_id, "tool_name": "Bash",
                            "tool_input": {"command": command, "description": "run"},
                            "tool_use_id": "toolu_" + uuid.uuid4().hex[:20]})

    def _edit_input(self, rel, tool, extra):
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        tool_input = {key: str(self.p.root / rel) if not rel.startswith("/") else rel}
        tool_input.update({"Edit": {"old_string": "a", "new_string": "b"}, "Write": {"content": "x"},
                           "MultiEdit": {"edits": [{"old_string": "a", "new_string": "b"}]},
                           "NotebookEdit": {"new_source": "x"}}[tool])
        tool_input.update(extra)
        return tool_input

    def pre_edit(self, rel, tool="Edit", agent_id=None, **extra):
        """Claude is about to change a file (Edit, Write, MultiEdit or NotebookEdit): the PreToolUse payload."""
        payload = {**self._base("PreToolUse"), "permission_mode": "default", "prompt_id": self.prompt_id,
                   "tool_name": tool, "tool_input": self._edit_input(rel, tool, extra),
                   "tool_use_id": "toolu_" + uuid.uuid4().hex[:20]}
        if agent_id:
            payload.update(agent_id=agent_id, agent_type="general-purpose")
        return self.p.hook(payload)

    def post_edit(self, rel, tool="Edit", agent_id=None, **extra):
        """A file change that went through: the PostToolUse payload of an Edit, Write, MultiEdit or NotebookEdit."""
        return self.post_tool(tool, self._edit_input(rel, tool, extra), agent_id)

    def add(self, lesson, *flags):
        """Claude records a lesson: the PreToolUse check, then the CLI itself. `flags` are what Claude adds
        when `nsit add` asks it to decide about a possible conflict (--distinct, --supersedes L-0001, ...).
        Like Claude's Bash tool, it runs with what this session's SessionStart put in its env file."""
        return self.p.nsit("add", *flags, stdin=json.dumps(lesson), env_file=self.env_file)

    def compact(self):
        """The context was summarised: Claude Code starts the session again with source "compact"."""
        return self.start(source="compact")

    def post_tool(self, tool_name, tool_input, agent_id=None):
        """A finished tool call. A subagent's payloads carry agent_id and agent_type; the main agent's do not."""
        payload = {**self._base("PostToolUse"), "permission_mode": "default", "prompt_id": self.prompt_id,
                   "tool_name": tool_name, "tool_input": tool_input, "tool_response": {},
                   "tool_use_id": "toolu_" + uuid.uuid4().hex[:20], "duration_ms": 5}
        if agent_id:
            payload.update(agent_id=agent_id, agent_type="general-purpose")
        return self.p.hook(payload)

    def bash_ok(self, command, agent_id=None):
        """A Bash call that succeeded: PostToolUse."""
        return self.post_tool("Bash", {"command": command, "description": "run"}, agent_id)

    def bash_failed(self, command, error="Exit code 1\nboom", interrupt=False, agent_id=None):
        """A Bash call that failed: PostToolUseFailure (a call refused by permissions fires nothing)."""
        payload = {**self._base("PostToolUseFailure"), "permission_mode": "default", "prompt_id": self.prompt_id,
                   "tool_name": "Bash", "tool_input": {"command": command, "description": "run"},
                   "tool_use_id": "toolu_" + uuid.uuid4().hex[:20], "error": error, "is_interrupt": interrupt,
                   "duration_ms": 5}
        if agent_id:
            payload.update(agent_id=agent_id, agent_type="general-purpose")
        return self.p.hook(payload)

    def read(self, rel, agent_id=None):
        return self.post_tool("Read", {"file_path": str(self.p.root / rel)}, agent_id)

    def grep(self, pattern, path=None, glob=None, agent_id=None):
        tool_input = {"pattern": pattern}
        if path:
            tool_input["path"] = str(self.p.root / path)
        if glob:
            tool_input["glob"] = glob
        return self.post_tool("Grep", tool_input, agent_id)

    def glob(self, pattern, path=None, agent_id=None):
        tool_input = {"pattern": pattern}
        if path:
            tool_input["path"] = str(self.p.root / path)
        return self.post_tool("Glob", tool_input, agent_id)


def split_listing(out):
    """`nsit list` output as (the lessons that still apply, the "Ended" section or "")."""
    head, sep, rest = out.partition("Ended (")
    return head, sep + rest


def lesson(**over):
    """A complete always-on lesson as Claude would send it to `nsit add`."""
    base = {
        "rule": "Keep money amounts as integer cents.",
        "why": "Float rounding put wrong totals on invoices.",
        "source": {"by": "user", "words": "keep money as integer cents"},
        "scope": {"always": True},
    }
    base.update(over)
    return base


class PluginTest(unittest.TestCase):
    def setUp(self):
        self.project = Project.make(self)
