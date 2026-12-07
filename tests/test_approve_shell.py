"""The auto-approval checked against the shell itself (#43).

Every command the approver lets through without a prompt is run by bash, and by zsh where it is installed,
with nothing on PATH but a stub `nsit` that logs its arguments. The shell must run that stub exactly once
and do nothing else: no other program looked up, no output of its own, no file written. This checks what
the shell does with the command, not what the approver's pattern hopes it does.
"""
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness import CLI, PLUGIN

PAYLOADS = ("'\";touch PWNED #'", "\"';touch PWNED #\"", "; touch PWNED", "\\; touch PWNED")


def corpus():
    """The approved shapes the plugin relies on, then a fixed set of variations around the program word."""
    yield from (
        "nsit list", "nsit help", "'nsit' list", '"nsit" list', f"{CLI} list", f"'{CLI}' list", f'"{CLI}" list',
        "nsit add <<'EOF'\n{\"rule\": \"x\"}\nEOF",
        f"'{CLI}' add <<'EOF'\n{{}}\nEOF",
        'nsit skip --reason "a one-off request, for this task only"', "nsit skip --reason 'one-off'",
        "nsit discard D-0001", "nsit end L-0001 --because 'it is merged'",
    )
    marks = ("", "'", '"', "\\", "$", "$'", "`")
    for name in ("nsit", str(CLI)):
        progs = {f"{a}{name}{b}" for a, b in itertools.product(marks, repeat=2)}
        progs |= {name[:1] + m + name[1:] for m in marks} | {name[:-1] + m + name[-1:] for m in marks}
        for prog in sorted(progs):
            yield f"{prog} list"
            for payload in PAYLOADS:
                yield f"{prog} list {payload}"
                yield f"{prog} add <<'EOF'\n{payload}\nEOF"
                yield f"{prog} add <<'EOF'\n{{}}\nEOF\n{payload}"
    # Line ends and spaces the shell reads differently from a plain space or newline
    yield from (
        "nsit list\r", "nsit list\r\ntouch PWNED", "nsit add <<'EOF'\r\n{}\r\nEOF\r\ntouch PWNED",
        "nsit add <<'EOF'\n{}\nEOF\r\ntouch PWNED", "nsit add <<'EOF'\n{}\nEOF \ntouch PWNED",
        "nsit add <<-'EOF'\n{}\n\tEOF\ntouch PWNED", "nsit\u00a0list", "nsit list\u00a0;touch PWNED",
        "nsit list\u2028touch PWNED", "nsit list\x0btouch PWNED", "nsit list\x0ctouch PWNED",
        "nsit add <<'EOF'\n{}\nEOF\r", "nsit add <<'EOF'\n{}\nEOF  ", "nsit add <<'EOF'\n{}\nEOF\n",
        " nsit list", "\tnsit list", "\nnsit list",
    )
    # Characters Python counts as space round a word but the shell reads as part of it
    for odd in ("\u00a0", "\u2003", "\u2028", "\x0b", "\x0c", "\r", "\x1c", "\x1f", "\x85"):
        yield from (f"{odd}nsit list", f"nsit list{odd}", f"nsit{odd} list", f"nsit add <<'EOF'\n{{}}\nEOF{odd}")


def approved(commands, lib=PLUGIN / "lib"):
    """The commands the plugin's approver accepts, asked in one process."""
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); from nsit.approve import is_exact_nsit; "
            "print(json.dumps([c for c in json.load(sys.stdin) if is_exact_nsit(c)]))")
    r = subprocess.run([sys.executable, "-I", "-c", code, str(lib)], input=json.dumps(commands),
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


class ApprovedMeansOneNsitCall(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls"
        self.stub = self.bin / "nsit"
        self.stub.write_text(f"#!/bin/sh\nprintf 'call\\n' >> '{self.log}'\n")
        self.stub.chmod(0o755)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.commands = approved([c for c in corpus() if "\x00" not in c])

    def test_the_corpus_holds_what_the_plugin_relies_on(self):
        for cmd in ("nsit list", "'nsit' list", '"nsit" list', f"{CLI} list", f"'{CLI}' add <<'EOF'\n{{}}\nEOF",
                    "nsit add <<'EOF'\n{\"rule\": \"x\"}\nEOF"):
            with self.subTest(cmd=cmd):
                self.assertIn(cmd, self.commands)

    def test_a_nul_byte_is_never_approved(self):
        self.assertEqual(approved(["nsit list\x00;touch PWNED", "nsit\x00 list"]), [])

    def test_the_heredoc_ends_on_its_delimiter_alone(self):
        # The shell ends the heredoc only on a line that is exactly the delimiter
        self.assertEqual(approved(["nsit add <<'EOF'\n{}\nEOF\r", "nsit add <<'EOF'\n{}\nEOF  ",
                                   "nsit add <<'EOF'\n{}\nEOF\t"]), [])

    def test_a_cli_path_the_shell_would_split_is_approved_only_in_quotes(self):
        home = self.tmp / "plug;in$x"
        shutil.copytree(PLUGIN / "lib", home / "lib")
        cli = os.path.realpath(home / "bin" / "nsit")
        self.assertEqual(approved([f"{cli} list", f"'{cli}' list", f'"{cli}" list'], lib=home / "lib"),
                         [f"'{cli}' list"])

    def run_in(self, shell):
        argv = {"bash": ["--noprofile", "--norc", "-c"], "zsh": ["-f", "-c"]}[shell]
        for cmd in self.commands:
            with self.subTest(shell=shell, cmd=cmd):
                self.log.unlink(missing_ok=True)
                # the stub stands in for the plugin's own CLI path too
                r = subprocess.run(["/usr/bin/env", "-i", f"PATH={self.bin}", shutil.which(shell), *argv,
                                    cmd.replace(str(CLI), str(self.stub))],
                                   cwd=self.work, capture_output=True, text=True, errors="replace", timeout=10)
                calls = self.log.read_text().count("call") if self.log.exists() else 0
                self.assertEqual((calls, r.returncode, r.stdout, r.stderr, os.listdir(self.work)), (1, 0, "", "", []))

    def test_bash_runs_exactly_one_nsit_call(self):
        self.run_in("bash")

    def test_zsh_runs_exactly_one_nsit_call(self):
        if not shutil.which("zsh"):
            self.skipTest("zsh is not installed, so the approved commands were checked in bash only")
        self.run_in("zsh")


if __name__ == "__main__":
    unittest.main()
