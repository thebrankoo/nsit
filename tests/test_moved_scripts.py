"""`stale.moved_scripts`: a Bash command that runs a script git shows moved is named with where it is now, before it
runs. Real git, real `git mv`. The library is called in an isolated process, as the other tests do."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness import PLUGIN

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
SEED = ("scripts/seed_db.sh", "bin/seed.sh")

PROG = """
import json, sys
sys.path.insert(0, sys.argv[1])
from nsit import stale
p = json.load(sys.stdin)
calls = []
real_git = stale._git
def counting_git(root, *args, **kw):
    calls.append(list(args))
    return real_git(root, *args, **kw)
stale._git = counting_git
out = stale.moved_scripts(p["root"], p["cwd"], p["command"])
print(json.dumps({"out": out, "git_calls": calls}))
"""


def ask(root, command, cwd=None):
    """(moved_scripts result, git calls made) for `command` run in `root`, in one isolated process."""
    payload = {"root": str(root), "cwd": str(cwd or root), "command": command}
    r = subprocess.run([sys.executable, "-I", "-c", PROG, str(PLUGIN / "lib")], input=json.dumps(payload),
                       capture_output=True, text=True, check=True)
    got = json.loads(r.stdout)
    return [tuple(x) for x in got["out"]], got["git_calls"]


def moved(root, command, cwd=None):
    return ask(root, command, cwd)[0]


class MovedScripts(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nsit-moved-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q")
        self.write("scripts/seed_db.sh", "echo seed\n")
        self.write("scripts/other.sh", "echo other\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "the app")

    def git(self, *args):
        r = subprocess.run(GIT + list(args), cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout

    def write(self, rel, text):
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def move_seed(self):
        self.write("bin/.keep", "")
        self.git("mv", "scripts/seed_db.sh", "bin/seed.sh")

    def test_a_script_git_moved_is_named_with_its_new_place(self):
        self.move_seed()
        for command in ["scripts/seed_db.sh", "./scripts/seed_db.sh", "bash scripts/seed_db.sh",
                        "FOO=1 scripts/seed_db.sh --fast", "make build && scripts/seed_db.sh"]:
            with self.subTest(command=command):
                self.assertEqual(moved(self.root, command), [SEED])

    def test_a_committed_rename_is_followed_too(self):
        self.move_seed()
        self.git("commit", "-qm", "move the seed")
        self.assertEqual(moved(self.root, "scripts/seed_db.sh"), [SEED])

    def test_a_plain_mv_of_a_tracked_file_is_followed(self):
        (self.root / "bin").mkdir()
        (self.root / "scripts/seed_db.sh").rename(self.root / "bin/seed.sh")
        self.assertEqual(moved(self.root, "scripts/seed_db.sh"), [SEED])

    def test_the_script_in_place_makes_no_git_call(self):
        found, calls = ask(self.root, "scripts/other.sh && bash scripts/other.sh")
        self.assertEqual(found, [])
        self.assertEqual(calls, [])

    def test_a_script_in_place_makes_no_git_call_even_when_another_moved(self):
        self.move_seed()
        found, calls = ask(self.root, "scripts/other.sh")
        self.assertEqual(found, [])
        self.assertEqual(calls, [])

    def test_nothing_is_named_when_the_path_is_missing_and_never_in_git(self):
        self.assertEqual(moved(self.root, "scripts/never_existed.sh"), [])

    def test_nothing_is_named_when_the_script_was_deleted_with_no_rename(self):
        self.git("rm", "-q", "scripts/seed_db.sh")
        self.assertEqual(moved(self.root, "scripts/seed_db.sh"), [])

    def test_commands_that_run_no_moved_script_name_nothing(self):
        self.move_seed()
        for command in ["ls", "npm test", "bash -c \"scripts/seed_db.sh\"", "cd sub && scripts/seed_db.sh",
                        "$DIR/seed.sh", "echo scripts/seed_db.sh", "git mv scripts/seed_db.sh x.sh",
                        "cat scripts/seed_db.sh", "scripts/*.sh"]:
            with self.subTest(command=command):
                self.assertEqual(moved(self.root, command), [])

    def test_a_bare_interpreter_argument_is_a_script(self):
        self.move_seed()
        self.assertEqual(moved(self.root, "sh scripts/seed_db.sh"), [SEED])
        self.assertEqual(moved(self.root, "python3 -m seed_db"), [])

    def test_a_bare_script_name_after_an_interpreter_is_looked_up_in_the_cwd(self):
        self.write("tools/run.sh", "echo run\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "tools")
        self.git("mv", "tools/run.sh", "tools/go.sh")
        self.assertEqual(moved(self.root, "bash run.sh", cwd=self.root / "tools"), [("tools/run.sh", "tools/go.sh")])

    def test_a_non_git_project_names_nothing(self):
        plain = Path(tempfile.mkdtemp(prefix="nsit-plain-"))
        self.addCleanup(shutil.rmtree, plain, True)
        self.assertEqual(moved(plain, "scripts/seed_db.sh"), [])

    def test_odd_input_names_nothing_and_does_not_raise(self):
        self.move_seed()
        self.assertEqual(moved(self.root, None), [])
        self.assertEqual(moved(self.root, "echo \"scripts/seed_db.sh"), [])
        self.assertEqual(moved(self.root, "bash \"scripts/seed_db.sh"), [])
        self.assertEqual(moved(self.root, ""), [])

    def test_the_same_script_named_twice_is_listed_once(self):
        self.move_seed()
        self.assertEqual(moved(self.root, "scripts/seed_db.sh && scripts/seed_db.sh"), [SEED])


if __name__ == "__main__":
    unittest.main()
