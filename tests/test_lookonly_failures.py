"""Issue #65: a look-only command that finds nothing is not a failure worth keeping, and an error line must read
like an error."""
import json
import subprocess
import sys
import unittest

from harness import PLUGIN, PluginTest, Session

from test_failures import NPM_ERR


def error_lines(errors):
    """`first_error_line` of each text, asked in one process."""
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); from nsit.failures import first_error_line; "
            "print(json.dumps([first_error_line(e) for e in json.load(sys.stdin)]))")
    r = subprocess.run([sys.executable, "-I", "-c", code, str(PLUGIN / "lib")], input=json.dumps(errors),
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


class LookOnlyTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("look around")

    def kept(self):
        path = self.project.store / "failures.json"
        return json.loads(path.read_text()) if path.exists() else []


class ALookOnlyCommandThatFindsNothing(LookOnlyTest):
    def test_none_of_them_is_kept(self):
        for command in ("ls a missing-dir 2>/dev/null", "grep -r foo . | head", "test -f nothing", "find . -name x",
                        "which tmux", "cat nothing", "cd app && ls missing"):
            r = self.s.bash_failed(command, "Exit code 1\na-file")
            self.assertEqual(r.out, "", command)
        self.assertEqual(self.kept(), [])

    def test_a_command_of_several_looks_is_not_kept(self):
        self.s.bash_failed("which brew tmux pip3; ls ~/missing 2>/dev/null", "Exit code 2\na-file")
        self.assertEqual(self.kept(), [])

    def test_a_looking_command_before_the_failing_part_does_not_hide_it(self):
        self.s.bash_failed("ls; npm test", NPM_ERR)
        self.assertEqual([e["command"] for e in self.kept()], ["npm test"])

    def test_a_looking_command_after_or_piped_from_the_failing_part_does_not_hide_it(self):
        for command in ("npm test | tail -20", "npm test 2>&1 | grep FAIL", "npm test; echo done",
                        "git push || echo failed"):
            self.s.bash_failed(command, NPM_ERR)
        self.assertEqual(len(self.kept()), 4)


class OtherFailuresAreStillKept(LookOnlyTest):
    def test_npm_python_and_git_failures(self):
        for command in ("npm test", "python3 x.py", "git push"):
            self.s.bash_failed(command, "Exit code 1\nfatal: something went wrong")
        self.assertEqual([e["command"] for e in self.kept()], ["npm test", "python3 x.py", "git push"])


class TheErrorLine(LookOnlyTest):
    def test_normal_output_is_not_an_error_line(self):
        self.assertEqual(error_lines(["Exit code 1\na-file", "a-file\nb-file", ""]), ["", "", ""])

    def test_a_real_error_line_is_returned_and_the_status_line_is_not(self):
        self.assertEqual(error_lines([NPM_ERR, "ok\nboom: not found\nExit code 1"]),
                         ['npm error Missing script: "test"', "boom: not found"])

    def test_a_failure_without_an_error_line_keeps_its_status_not_its_output(self):
        self.s.bash_failed("./build.sh", "Exit code 3\nstep one done\nstep two done")
        self.assertEqual([e["error"] for e in self.kept()], ["Exit code 3"])
        self.s.bash_failed("./other.sh", "step one done")
        self.assertEqual(self.kept()[-1]["error"], "Command failed")


if __name__ == "__main__":
    unittest.main()
