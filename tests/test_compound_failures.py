"""Issue #61: a failure inside a compound command (files written with heredocs, then `npm test`) keeps the part
that ran, so it can become a lesson scoped to that part."""
import json
import unittest

from harness import PluginTest, Session

from test_failures import NPM_ERR

WORKED = "npm run test:unit"
SHORT = "cat > a.js <<'EOF'\nconst x = 1;\nEOF\nnpm test"
JS = ("// Apply a percentage discount; amounts are integer cents.\n"
      "export function applyDiscount(totalCents, percent) {\n"
      "  if (!Number.isInteger(totalCents) || totalCents < 0) throw new Error('must be a non-negative int');\n"
      "  if (percent < 0 || percent > 100) throw new Error('percent must be 0..100');\n"
      "  const off = Math.round(totalCents * percent / 100) | 0;\n"
      "  return totalCents - off > 0 ? totalCents - off : 0;\n"
      "}\n"
      "export const cases = [[1000, 10, 900], [999, 50, 500], [0, 20, 0]];\n"
      "for (const [t, p, want] of cases) { if (applyDiscount(t, p) !== want) console.log('<bad>', t, p); }\n")
LONG = "cat > a.js <<'EOF'\n" + JS + "EOF\nnpm test"


def failure_lesson(**over):
    base = {"rule": "Run the unit tests with npm run test:unit; there is no npm test script.",
            "why": "package.json has no test script.",
            "source": {"by": "failure"},
            "scope": {"commands": ["^npm test"]},
            "from_failure": "F-0001"}
    base.update(over)
    return base


def frontmatter(path):
    return dict(line.split(": ", 1) for line in path.read_text().split("---")[1].strip().splitlines())


class CompoundTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("add a discount function and run the tests")

    def new_session(self):
        s = Session(self.project)
        s.start()
        s.say("run the tests")
        return s

    def kept_failures(self):
        return json.loads((self.project.store / "failures.json").read_text())


class AHeredocThenTheTests(CompoundTest):
    def check_offered_and_recorded(self, command):
        self.s.bash_failed(command, NPM_ERR)
        ctx = self.s.bash_ok(WORKED).context()
        self.assertIsNotNone(ctx)
        self.assertIn("`npm test`", ctx)
        self.assertIn('npm error Missing script: "test"', ctx)
        self.assertIn(WORKED, ctx)
        self.assertIn('"^npm test( |$)"', ctx)
        r = self.s.add(failure_lesson())
        self.assertEqual(r.code, 0, r)
        evidence = json.loads(frontmatter(self.project.lesson_files()[0])["evidence"])
        self.assertEqual(evidence["command"], "npm test")
        self.assertEqual(evidence["error"], 'npm error Missing script: "test"')
        self.assertEqual(evidence["worked"], WORKED)

    def test_a_short_heredoc_then_npm_test_is_offered_and_recorded_as_npm_test(self):
        self.check_offered_and_recorded(SHORT)

    def test_a_long_heredoc_then_npm_test_is_offered_and_recorded_as_npm_test(self):
        self.check_offered_and_recorded(LONG)

    def test_the_command_that_worked_is_kept_as_its_main_part_too(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok("cat > b.js <<'EOF'\nconst y = 2;\nEOF\n" + WORKED)
        self.assertEqual(self.kept_failures()[0]["worked"], WORKED)

    def test_a_cd_and_env_assignment_in_front_still_keep_npm_test(self):
        self.s.bash_failed("cd app && FOO=1 npm test", NPM_ERR)
        self.assertEqual(self.kept_failures()[0]["command"], "npm test")
        self.assertIn('"^npm test( |$)"', self.s.bash_ok("cd app && " + WORKED).context())
        self.assertEqual(self.s.add(failure_lesson()).code, 0)

    def test_the_same_compound_command_succeeding_on_retry_is_not_a_fix(self):
        self.s.bash_failed("cd app && npm test", NPM_ERR)
        self.assertIsNone(self.s.bash_ok("cd app && npm test").context())


class WhatARecordedLessonCovers(CompoundTest):
    def record(self, command=LONG):
        self.s.bash_failed(command, NPM_ERR)
        self.s.bash_ok(WORKED)
        self.assertEqual(self.s.add(failure_lesson()).code, 0)

    def test_repeating_the_heredoc_and_npm_test_counts_as_the_failed_command_but_the_fix_does_not(self):
        self.record()
        self.project.set_mode("L-0001", "block")
        s2 = self.new_session()
        self.assertEqual(json.loads(s2.pre_bash(SHORT).out)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(s2.pre_bash(WORKED).out, "")

    def test_a_scope_that_only_matches_text_inside_a_heredoc_body_does_not_cover_the_command(self):
        self.s.bash_failed(LONG, NPM_ERR)
        self.s.bash_ok(WORKED)
        r = self.s.add(failure_lesson(scope={"commands": ["totalCents"]}))
        self.assertNotEqual(r.code, 0)
        self.assertIn("^npm test", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_lesson_does_not_fire_on_text_inside_a_heredoc_body(self):
        self.record()
        s2 = self.new_session()
        body = "cat > notes.md <<'EOF'\nrun npm test here\nnpm test\nEOF\nls"
        self.assertEqual(s2.bash_failed(body, "Exit code 1\nboom").out, "")
        self.assertIn("test:unit", s2.bash_failed("cat > a.js <<EOF\nx\nEOF\nnpm test", NPM_ERR).context())

    def test_the_command_that_opens_a_heredoc_is_still_a_part(self):
        self.s.bash_failed("npm test; cat > log <<EOF\nlater\nEOF", NPM_ERR)
        self.assertEqual(self.kept_failures()[0]["command"], "cat > log <<EOF")
        self.s.bash_failed("cat > a.js <<-'EOF'\n\tx\n\tEOF\nnpm test", NPM_ERR)
        self.assertEqual(self.kept_failures()[1]["command"], "npm test")

    def test_a_here_string_or_a_shift_is_not_a_heredoc(self):
        self.s.bash_failed("cat <<<word\nnpm test", NPM_ERR)
        self.s.bash_failed("echo $((1<<2))\nnpm test", NPM_ERR)
        self.assertEqual([f["command"] for f in self.kept_failures()], ["npm test"])

    def test_odd_shell_forms_do_not_hide_the_main_part_or_leave_a_body_in(self):
        forms = ["echo $((x<<EOF))\nnpm test", "# cat <<EOF\nnpm test", "cat <<END-X\nnpm run bad\nEND-X\nnpm test",
                 "cat <<\\EOF\nnpm run bad\nEOF\nnpm test"]
        for command in forms:
            with self.subTest(command=command):
                s2 = self.new_session()
                s2.bash_failed(command, NPM_ERR)
                self.assertEqual(self.kept_failures()[-1]["command"], "npm test")

    def test_other_heredoc_forms_are_skipped(self):
        for opener in ("<<EOF", '<<"EOF"', "<<-EOF", "<< 'EOF'"):
            with self.subTest(opener=opener):
                s2 = self.new_session()
                s2.bash_failed(f"cat {opener}\nEOF\nmake build\n", "Exit code 2\nno rule")
        self.assertEqual({f["command"] for f in self.kept_failures()}, {"make build"})


class NothingSecretIsKept(CompoundTest):
    TOKEN = "ghp" + "_" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ" + "x1y2z3"

    def test_a_secret_in_the_heredoc_body_or_before_the_main_part_is_kept_nowhere(self):
        command = (f"export API_TOKEN={self.TOKEN}\ncat > a.js <<'EOF'\nconst t = '{self.TOKEN}';\nEOF\n"
                   f"DB_PASSWORD=hunter2hunter2 npm test")
        self.s.bash_failed(command, NPM_ERR)
        self.s.bash_ok(WORKED)
        self.s.add(failure_lesson())
        everything = "\n".join(f.read_text() for f in self.project.store.rglob("*") if f.is_file())
        for secret in ("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", "hunter2hunter2"):
            self.assertNotIn(secret, everything)
        self.assertEqual(self.kept_failures()[0]["command"], "npm test")


if __name__ == "__main__":
    unittest.main()
