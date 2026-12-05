"""Issue #12: instruction files stay short and never say two opposite things (ADR 0002).

`nsit fix-instructions` runs the contradiction search over the lines of `CLAUDE.md` and `.claude/rules/`. It only
reports: Claude replaces the line in place with its Edit tool, so the person approves the edit. A lesson is never
appended to an instruction file, and `nsit add` points Claude at a contradicting line."""
import json
import subprocess
import unittest

from harness import PluginTest, Session, lesson

PNPM = dict(rule="Use pnpm to install packages.", why="npm rewrites the lockfile.",
            source={"by": "user", "words": "we use pnpm here, npm rewrites the lockfile"},
            scope={"tasks": ["install", "dependencies"]})
CLAUDE_MD = """# Notes

Use npm to install packages.
Run the tests with `make test`.
"""


class FixInstructions(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("we use pnpm here, npm rewrites the lockfile")

    def write(self, rel, text):
        path = self.project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def record(self, **over):
        r = self.project.nsit("add", stdin=json.dumps(lesson(**over)))
        self.assertEqual(r.code, 0, r)
        return r

    def fix(self):
        r = self.project.nsit("fix-instructions")
        self.assertEqual(r.code, 0, r)
        return r.out

    def commit(self, message="change"):
        git = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
        subprocess.run(git + ["add", "-A"], cwd=self.project.root, check=True)
        subprocess.run(git + ["commit", "-qm", message], cwd=self.project.root, check=True)

    # --- contradictions ---------------------------------------------------------------------------

    def test_a_line_a_lesson_contradicts_is_reported_with_where_and_what_to_do(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        self.record(**PNPM)
        out = self.fix()
        self.assertIn("CLAUDE.md:3", out)
        self.assertIn("Use npm to install packages.", out)
        self.assertIn("L-0001", out)
        self.assertIn("Use pnpm to install packages.", out)
        self.assertRegex(out, r"(?i)replace")
        self.assertNotIn("make test", out)  # the other line has nothing to do with it

    def test_reporting_never_changes_an_instruction_file(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        self.record(**PNPM)
        self.fix()
        self.assertEqual((self.project.root / "CLAUDE.md").read_text(), CLAUDE_MD)

    def test_replacing_the_line_in_place_leaves_nothing_to_fix_and_adds_no_line(self):
        path = self.write("CLAUDE.md", CLAUDE_MD)
        self.record(**PNPM)
        before = path.read_text().splitlines()
        path.write_text(path.read_text().replace("Use npm to install packages.", "Use pnpm to install packages."))
        after = path.read_text().splitlines()
        self.assertEqual(len(after), len(before))
        self.assertIn("looks clean", self.fix())
        self.assertNotIn("lesson", path.read_text().lower())

    def test_the_search_finds_a_rival_tool_even_when_the_lesson_never_names_it(self):
        self.write("CLAUDE.md", "Use npm.\n")
        self.record(rule="Use pnpm.", why="The lockfile.", source={"by": "user", "words": "pnpm please"},
                    scope={"always": True})
        self.assertIn("CLAUDE.md:1", self.fix())

    def test_a_line_that_agrees_with_the_lesson_is_not_reported(self):
        self.write("CLAUDE.md", "Use pnpm to install packages.\nnpm is not used here, pnpm is.\n")
        self.record(**PNPM)
        self.assertIn("looks clean", self.fix())

    def test_rules_files_are_searched_and_named_by_path(self):
        self.write(".claude/rules/packages.md", "Always use npm for installing packages.\n")
        self.record(**PNPM)
        out = self.fix()
        self.assertIn(".claude/rules/packages.md:1", out)

    def test_a_rules_file_scoped_to_other_paths_is_not_a_conflict_for_a_lesson_about_a_path(self):
        self.write(".claude/rules/api.md", '---\npaths:\n  - "api/**"\n---\nUse npm to install packages.\n')
        self.record(rule="Use pnpm to install packages in web/.", why="The web app is a pnpm workspace.",
                    source={"by": "user", "words": "web uses pnpm"}, scope={"paths": ["web/**"]})
        self.assertIn("looks clean", self.fix())

    def test_a_rules_file_scoped_to_the_same_paths_is_reported_and_its_frontmatter_is_not_a_line(self):
        self.write(".claude/rules/web.md", '---\npaths:\n  - "web/**"\n---\nUse npm to install packages.\n')
        self.record(rule="Use pnpm to install packages in web/.", why="The web app is a pnpm workspace.",
                    source={"by": "user", "words": "web uses pnpm"}, scope={"paths": ["web/**"]})
        out = self.fix()
        self.assertIn(".claude/rules/web.md:5", out)
        self.assertNotIn("paths:", out)

    def test_headings_code_blocks_comments_and_blank_lines_are_not_instructions(self):
        self.write("CLAUDE.md", "# Use npm\n\n<!-- Use npm to install packages. -->\n```\nUse npm to install packages.\n```\n")
        self.record(**PNPM)
        self.assertIn("looks clean", self.fix())

    def test_an_ended_lesson_contradicts_nothing(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        self.record(**PNPM)
        self.assertEqual(self.project.nsit("end", "L-0001", "--because", "we went back to npm").code, 0)
        self.assertIn("looks clean", self.fix())

    def test_a_line_that_looks_like_a_secret_is_withheld(self):
        self.write("CLAUDE.md", "Use npm to install packages, token ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8" + "\n")
        self.record(**PNPM)
        out = self.fix()
        self.assertIn("CLAUDE.md:1", out)
        self.assertNotIn("ghp_a1B2", out)

    # --- duplicates -------------------------------------------------------------------------------

    def test_two_duplicate_lines_are_reported_to_be_merged_into_one(self):
        self.write("CLAUDE.md", "Run the tests with `make test`.\nUse tabs.\n")
        self.write(".claude/rules/testing.md", "Run the tests with make test.\n")
        out = self.fix()
        self.assertIn("CLAUDE.md:1", out)
        self.assertIn(".claude/rules/testing.md:1", out)
        self.assertRegex(out, r"(?i)merge|keep one")
        self.assertNotIn("Use tabs", out)

    def test_duplicates_within_one_file_are_found(self):
        self.write("CLAUDE.md", "Keep money as integer cents.\n\nKeep money as integer cents!\n")
        out = self.fix()
        self.assertIn("CLAUDE.md:1", out)
        self.assertIn("CLAUDE.md:3", out)

    def test_different_lines_with_a_few_words_in_common_are_not_duplicates(self):
        self.write("CLAUDE.md", "Run the tests with make test.\nRun the linter with make lint.\n")
        self.assertIn("looks clean", self.fix())

    # --- moved paths ------------------------------------------------------------------------------

    def test_a_path_that_moved_is_reported_with_its_new_place(self):
        self.write("src/config.js", "module.exports = {};\n")
        self.write("CLAUDE.md", "Settings live in `src/config.js`.\n")
        self.commit("add")
        self.assertIn("looks clean", self.fix())
        (self.project.root / "src" / "settings").mkdir()
        subprocess.run(["git", "mv", "src/config.js", "src/settings/config.js"], cwd=self.project.root, check=True)
        self.commit("move")
        out = self.fix()
        self.assertIn("CLAUDE.md:1", out)
        self.assertIn("src/config.js", out)
        self.assertIn("src/settings/config.js", out)

    def test_a_moved_path_is_found_by_its_name_when_there_is_no_history(self):
        self.write("lib/util/dates.js", "x\n")
        self.write("CLAUDE.md", "Date helpers are in lib/dates.js.\n")
        out = self.fix()
        self.assertIn("lib/util/dates.js", out)

    def test_a_path_that_is_gone_is_reported_without_a_new_place(self):
        self.write("CLAUDE.md", "Never edit `legacy/old.py`.\n")
        out = self.fix()
        self.assertIn("legacy/old.py", out)
        self.assertRegex(out, r"(?i)no longer exists")

    def test_paths_that_exist_urls_globs_and_commands_are_not_reported(self):
        self.write("src/app.js", "x\n")
        self.write("CLAUDE.md", "See https://example.com/docs/setup and `src/app.js`, tests in `tests/**/*.js`, "
                                "run `npm run build/prod`, and e.g. node.js or i.e. things.\n")
        self.assertIn("looks clean", self.fix())

    # --- never append -----------------------------------------------------------------------------

    def test_nsit_never_writes_a_lesson_into_an_instruction_file(self):
        claude = self.write("CLAUDE.md", CLAUDE_MD)
        rules = self.write(".claude/rules/a.md", "Be kind.\n")
        self.record(**PNPM)
        self.record(rule="Keep money as integer cents.", why="Floats.", scope={"always": True})
        self.project.nsit("list")
        self.fix()
        self.assertEqual(claude.read_text(), CLAUDE_MD)
        self.assertEqual(rules.read_text(), "Be kind.\n")
        self.assertFalse((self.project.root / "CLAUDE.local.md").exists())

    def test_with_no_instruction_files_there_is_nothing_to_fix(self):
        self.record(**PNPM)
        self.assertIn("looks clean", self.fix())
        self.assertFalse((self.project.root / "CLAUDE.md").exists())

    # --- nsit add points at the line --------------------------------------------------------------

    def test_add_points_claude_at_the_instruction_line_the_new_lesson_contradicts(self):
        claude = self.write("CLAUDE.md", CLAUDE_MD)
        r = self.record(**PNPM)
        self.assertIn("CLAUDE.md:3", r.out)
        self.assertIn("Use npm to install packages.", r.out)
        self.assertRegex(r.out, r"(?i)replace")
        self.assertRegex(r.out, r"(?i)not .*add .*lesson|never .*add")
        self.assertEqual(claude.read_text(), CLAUDE_MD)

    def test_add_says_nothing_about_instructions_when_none_contradicts(self):
        self.write("CLAUDE.md", CLAUDE_MD)
        r = self.record()
        self.assertNotIn("CLAUDE.md", r.out)

    def test_add_still_records_when_the_instruction_files_cannot_be_read(self):
        (self.project.root / "CLAUDE.md").mkdir()  # a folder where a file should be
        r = self.record(**PNPM)
        self.assertIn("Recorded L-0001", r.out)

    # --- the command is usable ---------------------------------------------------------------------

    def test_help_lists_the_command(self):
        self.assertIn("fix-instructions", self.project.nsit("help").out)

    def test_the_command_runs_without_a_permission_prompt(self):
        r = self.s.pre_bash("nsit fix-instructions")
        self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_unknown_arguments_are_refused(self):
        r = self.project.nsit("fix-instructions", "--apply")
        self.assertEqual(r.code, 2)
        self.assertIn("fix-instructions", r.err)


if __name__ == "__main__":
    unittest.main()
