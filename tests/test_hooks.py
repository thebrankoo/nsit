"""Session state, auto-approval of `nsit`, fail-silent behaviour and the session-start digest caps."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from harness import CLI, PLUGIN, PluginTest, Session, lesson


class SessionState(PluginTest):
    def test_state_is_gitignored_and_empty_after_session_start(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("keep money as integer cents")
        state = self.project.store / ".state"
        self.assertTrue(any(state.iterdir()), "UserPromptSubmit should keep the turn in .state/")
        self.assertTrue(self.project.git_ignored(f".claude/nsit/.state/{s1.id}/turn.json"))

        s1.start(source="resume")  # a session start clears that session's own folder

        self.assertTrue(state.is_dir())
        self.assertEqual(list(state.iterdir()), [])
        self.assertFalse(self.project.git_ignored(".claude/nsit/lessons/L-0001-x.md"))
        self.assertFalse(self.project.git_ignored(".claude/nsit/log.jsonl"))

    def test_an_older_store_gets_the_union_merge_at_session_start_keeping_other_lines(self):  # #34
        Session(self.project).start()
        ga = self.project.store / ".gitattributes"
        self.assertEqual(ga.read_text(), "log.jsonl merge=union\n")
        ga.write_text("*.md text eol=lf\n")  # a store from before #34, with a line of the person's own
        Session(self.project).start()
        self.assertEqual(ga.read_text(), "*.md text eol=lf\nlog.jsonl merge=union\n")
        Session(self.project).start()  # nothing added twice
        self.assertEqual(ga.read_text(), "*.md text eol=lf\nlog.jsonl merge=union\n")

    def test_session_start_puts_the_cli_on_the_bash_path(self):
        env_file = self.project.root.parent / "claude-env.sh"
        env = self.project.env(CLAUDE_PROJECT_DIR=str(self.project.root), CLAUDE_ENV_FILE=str(env_file))
        for _ in range(2):
            self.project.hook({"session_id": "s", "cwd": str(self.project.root),
                               "hook_event_name": "SessionStart", "source": "startup"}, env=env)
        lines = env_file.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn(str(CLI.parent), lines[0])
        self.assertEqual(lines[1], "export NSIT_SESSION=s")  # `nsit add` finds its own session's turn (#40)


class AutoApprove(PluginTest):
    ADD = "nsit add <<'EOF'\n" + json.dumps(lesson()) + "\nEOF"

    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("keep money as integer cents")

    def decision(self, command):
        r = self.s.pre_bash(command)
        self.assertEqual(r.code, 0, r)
        if not r.out.strip():
            return None
        return r.json()["hookSpecificOutput"]["permissionDecision"]

    def test_exact_nsit_invocations_are_approved(self):
        for cmd in (self.ADD, "nsit list", "nsit help", f"{CLI} list", "nsit discard D-0001",
                    'nsit skip --reason "a one-off request, for this task only"', "nsit skip --reason 'one-off'", f"'{CLI}' add <<'EOF'\n{{}}\nEOF"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decision(cmd), "allow")

    def test_anything_more_than_nsit_is_left_to_the_person(self):
        for cmd in (
            "nsit add <<'EOF'\n{}\nEOF\nrm -rf x",
            "nsit add; rm -rf x",
            "nsit add && rm -rf x",
            "nsit add | tee x",
            "echo x && nsit add",
            "echo '{}' | nsit add",
            "nsit add <<EOF\n$(rm -rf x)\nEOF",
            "nsit add <<'EOF'\n{}\nEOF\nEOF",
            "nsit add <<'EOF'\n{}\nEOF; rm -rf x",
            "nsit add $(rm -rf x)",
            "nsit add `rm -rf x`",
            "nsit add > ~/.bashrc",
            "nsit rm-everything",
            "/tmp/nsit add",
            "nsitx add",
            "NSIT=1 nsit add",
            'nsit skip --reason "$(rm -rf x)"',
            'nsit skip --reason "`rm -rf x`"',
            'nsit skip --reason "x" ; rm -rf x',
            'nsit skip --reason "x" && rm -rf x',
            'nsit skip --reason "a "b" c"',
            "nsit update",  # not built yet: approve only what exists
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.decision(cmd))

    def test_a_program_word_with_mismatched_quotes_is_not_nsit(self):
        # The shell reads `"nsit'` as the start of a quoted string, so what follows can end it and run more.
        for prog in ("\"nsit'", "'nsit\"", "nsit\"", "nsit'", "\"nsit", "'nsit", f"\"{CLI}'", f"'{CLI}\"", f"{CLI}'"):
            for cmd in (f"{prog} list",
                        f"{prog} list '\";touch PWNED #'",
                        f"{prog} add <<'EOF'\n\" ; touch PWNED #\nEOF"):
                with self.subTest(cmd=cmd):
                    self.assertIsNone(self.decision(cmd))

    def test_odd_quoting_line_ends_and_spaces_are_left_to_the_person(self):
        for cmd in ("$'nsit' list", "n\\sit list", "\\nsit list", "nsit\u00a0list", "nsit list\u00a0;touch PWNED",
                    "nsit list\r\ntouch PWNED", "nsit add <<'EOF'\r\n{}\r\nEOF\r\ntouch PWNED",
                    "nsit add <<'EOF'\n{}\nEOF\r\ntouch PWNED", "nsit add <<-'EOF'\n{}\n\tEOF\ntouch PWNED",
                    "nsit list\x00;touch PWNED"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.decision(cmd))

    def test_only_the_cli_path_itself_counts_not_a_way_round_to_it(self):
        link = Path(tempfile.mkdtemp()) / "nsit"
        self.addCleanup(shutil.rmtree, link.parent)
        link.symlink_to(CLI)
        for prog in (str(link), f"{CLI.parent}/../bin/nsit", f"{CLI.parent}//nsit"):
            with self.subTest(prog=prog):
                self.assertIsNone(self.decision(f"{prog} list"))

    def test_other_tools_are_left_alone(self):
        r = self.project.hook({"session_id": self.s.id, "cwd": str(self.project.root),
                               "hook_event_name": "PreToolUse", "tool_name": "Edit",
                               "tool_input": {"file_path": "x", "old_string": "nsit add", "new_string": ""}})
        self.assertEqual((r.code, r.out), (0, ""))


class FailSilent(PluginTest):
    def assert_silent(self, r):
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))

    def test_malformed_payloads(self):
        for raw in ("", "not json", "[]", "null", '{"hook_event_name": 5}', '{"hook_event_name": "SessionStart"'):
            with self.subTest(raw=raw):
                self.assert_silent(self.project.hook(None, raw=raw))

    def test_wrong_shapes_inside_a_known_event(self):
        base = {"session_id": "s", "cwd": str(self.project.root)}
        for payload in ({**base, "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": "nsit list"},
                        {**base, "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": 7}},
                        {**base, "hook_event_name": "UserPromptSubmit", "prompt": {"x": 1}}):
            with self.subTest(payload=payload):
                self.assert_silent(self.project.hook(payload))

    def test_missing_project_folder(self):
        gone = str(self.project.root.parent / "gone")
        env = self.project.env()  # no CLAUDE_PROJECT_DIR
        for event in ("SessionStart", "UserPromptSubmit", "PreToolUse"):
            with self.subTest(event=event):
                self.assert_silent(self.project.hook({"session_id": "s", "cwd": gone, "hook_event_name": event,
                                                      "prompt": "x", "tool_name": "Bash",
                                                      "tool_input": {"command": "nsit list"}}, env=env))
        self.assertFalse(Path(gone).exists())

    def test_no_store_yet_means_no_output_outside_session_start(self):
        r = Session(self.project).pre_bash("ls")
        self.assert_silent(r)
        self.assertFalse(self.project.store.exists())

    def test_unreadable_store_does_not_break_session_start(self):
        self.project.store.mkdir(parents=True)
        (self.project.store / "lessons").write_text("a file where a folder should be")
        r = Session(self.project).start()
        self.assertEqual(r.code, 0)
        self.assertEqual(r.err, "")

    def test_no_python3_or_git(self):
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty, True)
        env = self.project.env(PATH=empty, CLAUDE_PROJECT_DIR=str(self.project.root))
        r = self.project.hook({"session_id": "s", "cwd": str(self.project.root),
                               "hook_event_name": "SessionStart", "source": "startup"}, env=env)
        self.assert_silent(r)

    def test_no_git(self):
        bin_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, bin_dir, True)
        os.symlink(shutil.which("python3"), os.path.join(bin_dir, "python3"))
        env = self.project.env(PATH=bin_dir, CLAUDE_PROJECT_DIR=str(self.project.root))
        r = self.project.hook({"session_id": "s", "cwd": str(self.project.root),
                               "hook_event_name": "SessionStart", "source": "startup"}, env=env)
        self.assertEqual(r.code, 0)
        self.assertIn("nsit add", r.context())


class Digest(PluginTest):
    def add_many(self, n, rule_len=40):
        s = Session(self.project)
        s.start()
        s.say("rules")
        for i in range(n):
            rule = f"Rule number {i:02d} " + "x" * rule_len + "."
            r = s.add(lesson(rule=rule), "--distinct")
            self.assertEqual(r.code, 0, r)

    def lesson_lines(self, ctx):
        return [l for l in ctx.splitlines() if l.startswith("- ")]

    def assert_within_caps(self, ctx):
        self.assertLessEqual(len(ctx.splitlines()), 8, ctx)
        self.assertLessEqual(len(ctx), 1500, ctx)

    def test_a_few_always_on_lessons_are_all_shown(self):
        self.add_many(7)
        ctx = Session(self.project).start().context()
        self.assert_within_caps(ctx)
        lines = self.lesson_lines(ctx)
        self.assertEqual(len(lines), 7)
        self.assertFalse(any("more always-on" in l for l in lines))

    def test_the_rest_become_a_count_line(self):
        self.add_many(11)
        ctx = Session(self.project).start().context()
        self.assert_within_caps(ctx)
        lines = self.lesson_lines(ctx)
        self.assertRegex(lines[-1], r"\d+ more always-on lessons")
        self.assertIn("nsit list", lines[-1])
        shown = len(lines) - 1
        self.assertIn(f"{11 - shown} more always-on lessons", lines[-1])

    def test_long_lessons_stay_within_the_caps(self):
        self.add_many(8, rule_len=270)
        ctx = Session(self.project).start().context()
        self.assert_within_caps(ctx)
        lines = self.lesson_lines(ctx)
        self.assertRegex(lines[-1], r"\d+ more always-on lessons")
        self.assertTrue(all(l.endswith("…") for l in lines[:-1]))

    def test_commands_only_lessons_are_not_in_the_digest(self):
        s = Session(self.project)
        s.start()
        s.say("use pnpm")
        s.add(lesson(rule="Use pnpm, not npm.", scope={"commands": ["^npm "]}))
        self.assertNotIn("Use pnpm, not npm.", Session(self.project).start().context())
        self.assertNotIn("always-on", self.project.nsit("list").out)

    def test_a_commands_only_lesson_comes_up_after_its_first_matching_command(self):
        s = Session(self.project)
        s.start()
        s.say("lint the repo")
        s.add(lesson(rule="Lint from the repo root with npm run lint.", scope={"commands": ["^npm run lint"]}))
        self.assertIn("Lint from the repo root", s.bash_ok("npm run lint a").context())
        self.assertIsNone(s.bash_ok("npm run lint b").context())  # once per session, not on every matching command


class PluginLayout(unittest.TestCase):
    def test_post_tool_use_listens_to_reads_searches_commands_and_file_changes_only(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertEqual(hooks["PostToolUse"][0]["matcher"],
                         "Read|Grep|Glob|Bash|Edit|Write|MultiEdit|NotebookEdit")

    def test_every_hook_runs_the_dispatcher(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        for event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse"):
            with self.subTest(event=event):
                cmd = hooks[event][0]["hooks"][0]["command"]
                self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/nsit-hook", cmd)


if __name__ == "__main__":
    unittest.main()
