"""Issue #23: a hook reads and parses the lesson files once, however many steps it has.

Like OneGitSnapshot in test_end_conditions.py, it looks inside the plugin: it runs the hook dispatcher's own entry
point in a process with the lesson parser wrapped in a counter, since the number of parses cannot be seen from outside. What the hooks
answer is checked by the other test files, which run unchanged."""
import json
import subprocess
import sys
import unittest

from harness import PLUGIN, PluginTest, Result, Session, lesson

DRIVER = """
import sys
sys.path.insert(0, sys.argv[1])
from nsit import hooks, lesson
count = [0]
real = lesson.read  # lesson.parse is a thin wrapper around it, so both are counted
def counting(text):
    count[0] += 1
    return real(text)
lesson.read = counting
hooks.main(sys.stdin, sys.stdout)
sys.stderr.write("PARSES=%d" % count[0])
"""


class ReadOnceTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")
        self.parses = None
        self.project.hook = self.counting_hook  # every hook call of this test goes through the counter

    def counting_hook(self, payload):
        env = self.project.env(CLAUDE_PROJECT_DIR=str(self.project.root), CLAUDE_PLUGIN_ROOT=str(PLUGIN))
        proc = subprocess.run([sys.executable, "-I", "-c", DRIVER, str(PLUGIN / "lib")], input=json.dumps(payload),
                              capture_output=True, text=True, cwd=self.project.root, env=env, timeout=20)
        self.assertIn("PARSES=", proc.stderr, proc)
        self.parses = int(proc.stderr.rsplit("PARSES=", 1)[1])
        return Result(proc)

    def record(self, n, mode, scope_for):
        """n lessons in `mode`, each with the scope `scope_for(i)`."""
        for i in range(n):
            data = lesson(rule=f"Rule number {i} is kept.", scope=scope_for(i))
            self.assertEqual(self.s.add(data, "--distinct").code, 0)
        for f in self.project.lesson_files():
            self.project.set_mode("-".join(f.name.split("-")[:2]), mode)
        self.assertEqual(len(self.project.lesson_files()), n)

    def existing(self, rel):
        path = self.project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old\n")


class PreToolUse(ReadOnceTest):
    def test_an_edit_that_is_gated_reads_each_lesson_once(self):
        self.record(5, "gate", lambda i: {"paths": [f"src/area{i}/**"]})
        self.existing("src/area3/x.js")
        r = self.s.pre_edit("src/area3/x.js")
        self.assertIn('"deny"', r.out)  # the gate answered: both steps ran
        self.assertEqual(self.parses, 5)

    def test_an_edit_that_passes_both_steps_reads_each_lesson_once(self):
        self.record(5, "gate", lambda i: {"paths": [f"src/area{i}/**"]})
        self.existing("docs/x.md")
        r = self.s.pre_edit("docs/x.md")
        self.assertEqual(r.out.strip(), "")
        self.assertEqual(self.parses, 5)

    def test_an_edit_refused_by_a_block_lesson_reads_each_lesson_once(self):
        self.record(5, "block", lambda i: {"paths": [f"src/area{i}/**"]})
        self.existing("src/area2/x.js")
        r = self.s.pre_edit("src/area2/x.js")
        self.assertIn('"deny"', r.out)
        self.assertEqual(self.parses, 5)

    def test_a_write_to_a_new_file_reads_each_lesson_once(self):
        self.record(5, "remind", lambda i: {"paths": [f"src/area{i}/**"]})
        r = self.s.pre_edit("src/area1/new.js", tool="Write")
        self.assertIn('"deny"', r.out)
        self.assertEqual(self.parses, 5)

    def test_a_bash_command_reads_each_lesson_once(self):
        self.record(5, "gate", lambda i: {"commands": [f"^tool{i} "]})
        r = self.s.pre_bash("tool4 --go")
        self.assertIn('"deny"', r.out)
        self.assertEqual(self.parses, 5)
        r = self.s.pre_bash("ls")
        self.assertEqual(r.out.strip(), "")
        self.assertEqual(self.parses, 5)

    def test_a_bash_command_refused_by_a_block_lesson_reads_each_lesson_once(self):
        self.record(5, "block", lambda i: {"commands": [f"^tool{i} "]})
        r = self.s.pre_bash("tool0 --go")
        self.assertIn('"deny"', r.out)
        self.assertEqual(self.parses, 5)


class UserPromptSubmit(ReadOnceTest):
    def test_a_typed_prompt_reads_each_lesson_once(self):
        self.record(5, "remind", lambda i: {"tasks": [f"topic{i}", f"subject{i}"]})
        r = self.s.say("please work on topic2 now")
        self.assertIn("Rule number 2", r.context() or "")  # the injection step ran
        self.assertEqual(self.parses, 5)

    def test_a_typed_prompt_that_matches_nothing_reads_each_lesson_once(self):
        self.record(5, "remind", lambda i: {"tasks": [f"topic{i}", f"subject{i}"]})
        self.s.say("something else entirely")
        self.assertEqual(self.parses, 5)


if __name__ == "__main__":
    unittest.main()
