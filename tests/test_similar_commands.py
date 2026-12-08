"""Issue #64: a later success is offered as the fix for a failed command only when it is the same kind of command
(the same program and subcommand), never because of words inside quoted text."""
import json
import subprocess
import sys
import unittest

from harness import PLUGIN, PluginTest, Session

from test_failures import NPM_ERR

PYTHON_C = "python3 -c \"import json; json.loads('x')\""
GH_CREATE = 'gh issue create --title t --body "uses json and import and python3"'
LOOK_AROUND = ("git status; find . -name '*.py'; cat README.md; which brew tmux pip3; "
               "ls ~/Library/Caches/ms-playwright 2>/dev/null")


def ask(code, payload):
    """Run `code` (a Python expression over `payload`) with the plugin library, in one isolated process."""
    prog = ("import json, sys; sys.path.insert(0, sys.argv[1]); from nsit import failures, scope; "
            "p = json.load(sys.stdin); print(json.dumps(" + code + "))")
    r = subprocess.run([sys.executable, "-I", "-c", prog, str(PLUGIN / "lib")], input=json.dumps(payload),
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def similar(pairs):
    return ask("[failures.similar(a, b) for a, b in p]", pairs)


def hints(commands):
    return ask("[scope.command_hint(c) for c in p]", commands)


class SimilarCommands(unittest.TestCase):
    def test_words_inside_quotes_make_no_likeness(self):
        self.assertEqual(similar([[PYTHON_C, GH_CREATE], [LOOK_AROUND, GH_CREATE]]), [False, False])

    def test_the_package_managers_stand_in_for_each_other(self):
        pairs = [["npm test", "pnpm test"], ["npm test", "npm run test:unit"], ["npm test", "pnpm vitest run"],
                 ["npm test", "yarn test"], ["npx playwright test", "pnpm dlx playwright test"],
                 ["npm run build", "pnpm build"]]
        self.assertEqual(similar(pairs), [True] * len(pairs))

    def test_the_package_managers_do_different_things_too(self):
        pairs = [["npm test", "npm install"], ["npm run build", "pnpm vitest run"], ["pnpm install", "npm test"]]
        self.assertEqual(similar(pairs), [False] * len(pairs))

    def test_the_same_program_with_another_subcommand_is_not_a_fix(self):
        pairs = [["git push", "git status"], ["make build", "make test"], ["gh issue create", "gh issue list"],
                 ["docker run x", "docker build ."], ["python3 a.py", "python3 b.py"]]
        self.assertEqual(similar(pairs), [False] * len(pairs))

    def test_the_same_program_and_subcommand_is_a_fix(self):
        pairs = [["git push origin main", "git push --force-with-lease"], ["make build", "make build -j4"],
                 ["gh issue create --title a", "gh issue create --title b --body x"],
                 ["cd app && FOO=1 pip install x", "pip install -r requirements.txt"]]
        self.assertEqual(similar(pairs), [True] * len(pairs))

    def test_the_value_of_a_flag_is_not_a_subcommand(self):
        self.assertEqual(similar([["git push", "git -C app push"], ["git -C app push", "git status"],
                                  ["npm --prefix app test", "pnpm test"]]), [True, False, True])
        self.assertEqual(hints(["git -C app push", "npm --prefix app run build"]), ["^git push( |$)", "^npm run build( |$)"])

    def test_npx_and_dlx_are_package_managers(self):
        self.assertEqual(similar([["npx jest", "pnpm dlx jest"], ["npx jest", "pnpm install"]]), [True, False])

    def test_other_programs_are_not_a_fix(self):
        pairs = [["pip install x", "pip3 install x"], ["npm test", "make test"], ["curl x", "wget x"]]
        self.assertEqual(similar(pairs), [False] * len(pairs))

    def test_look_only_and_the_same_command_are_still_no_fix(self):
        self.assertEqual(similar([["npm test", "ls test"], ["npm test", "npm test"]]), [False, False])

    def test_the_hint_has_nothing_from_inside_quotes_or_heredocs(self):
        out = hints([PYTHON_C, GH_CREATE, "python3 - <<'EOF'\nimport json\nEOF", "gh issue create --body='uses json'",
                     "python3 -c 'import json' run"])
        self.assertEqual(out, ["^python3( |$)", "^gh issue( |$)", "^python3( |$)", "^gh issue( |$)",
                               "^python3( |$)"])

    def test_the_hint_still_names_the_program_and_what_it_is_told_to_do(self):
        out = hints(["cd app && FOO=1 sudo npm run build -- --watch", "npm test", "git push origin main", "make"])
        self.assertEqual(out, ["^npm run build( |$)", "^npm test( |$)", "^git push( |$)", "^make( |$)"])


class OfferedInASession(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("file the issue")

    def test_a_quoted_script_failure_is_not_fixed_by_an_unrelated_gh_command(self):
        self.s.bash_failed(PYTHON_C, "Exit code 1\nTraceback (most recent call last):\nJSONDecodeError")
        self.assertIsNone(self.s.bash_ok(GH_CREATE).context())

    def test_a_package_manager_swap_is_offered_with_a_hint_from_the_program_and_subcommand(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.assertIn('"^npm test( |$)"', self.s.bash_ok("pnpm test").context())


if __name__ == "__main__":
    unittest.main()
