"""Issue #10: lessons and instructions go stale when the code moves. A moved anchor is repaired from git's rename
history (and the change logged); a deleted one marks the lesson stale and session start says so; a `CLAUDE.md`
line naming a moved path is reported with its new location. Real git, real `git mv` and `mv`."""
import json
import subprocess
import unittest

from harness import PluginTest, Session, lesson

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
PRICING = lesson(rule="Do not change files in src/pages/pricing/.", scope={"paths": ["src/pages/pricing/**"]},
                 anchors=["src/pages/pricing/index.js"])


class StaleTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.write("src/pages/pricing/index.js", "export const price = 10;\n")
        self.write("src/pages/pricing/table.js", "export const rows = [];\n")
        self.write("src/utils/date.ts", "export const today = () => new Date();\n")
        self.write("src/legacy/old.js", "module.exports = 1;\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "the app")

    def git(self, *args):
        r = subprocess.run(GIT + list(args), cwd=self.project.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout

    def write(self, rel, text):
        f = self.project.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def sh(self, *argv):
        """What Claude's Bash tool would have run: the real command, in the project."""
        r = subprocess.run(list(argv), cwd=self.project.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)

    def record(self, data):
        s = Session(self.project)
        s.start()
        s.say("work on the project")
        r = s.add(data)
        self.assertEqual(r.code, 0, r)
        return s

    def keeps(self, lesson_id="L-0001"):
        """The lesson file as kept, whatever its status."""
        (f,) = [f for f in self.project.lesson_files() if f.name.startswith(lesson_id)]
        return f.read_text()

    def logged(self, action):
        return [e for e in self.project.log() if e.get("action") == action]

    def listing(self):
        return self.project.nsit("list").out


class RenamedAnchors(StaleTest):
    def test_git_mv_of_an_anchored_folder_repoints_anchors_and_scope_and_logs_it(self):
        s = self.record(PRICING)
        self.sh("git", "mv", "src/pages/pricing", "src/pages/billing")
        ctx = s.bash_ok("git mv src/pages/pricing src/pages/billing").context()

        text = self.keeps()
        self.assertIn('"src/pages/billing/index.js"', text)
        self.assertIn('"src/pages/billing/**"', text)
        self.assertIn('rule: "Do not change files in src/pages/billing/."', text)  # the sentence names the path too
        self.assertIn('"words": "work on the project"', text)  # what they said is never rewritten
        self.assertIn("src/pages/pricing", ctx)
        self.assertIn("src/pages/billing", ctx)
        (entry,) = self.logged("repair")
        self.assertEqual((entry["id"], entry["from"], entry["to"]), ("L-0001", "src/pages/pricing", "src/pages/billing"))

    def test_the_repaired_lesson_applies_at_the_new_path(self):
        s = self.record(PRICING)
        self.sh("git", "mv", "src/pages/pricing", "src/pages/billing")
        s.bash_ok("git mv src/pages/pricing src/pages/billing")
        s2 = Session(self.project)
        s2.start()
        ctx = s2.read("src/pages/billing/index.js").context()
        self.assertIn("Do not change files in src/pages/billing/.", ctx)
        self.assertIsNone(Session(self.project).read("src/pages/pricing/index.js").context())

    def test_a_plain_mv_that_git_never_saw_is_found_too(self):
        s = self.record(PRICING)
        self.sh("mv", "src/pages/pricing", "src/pages/billing")
        s.bash_ok("mv src/pages/pricing src/pages/billing")
        self.assertIn('"src/pages/billing/**"', self.keeps())

    def test_a_rename_that_was_committed_before_session_start_is_found_at_session_start(self):
        self.record(PRICING)
        self.sh("git", "mv", "src/pages/pricing", "src/pages/billing")
        self.git("commit", "-qm", "rename pricing to billing")
        ctx = Session(self.project).start().context()
        self.assertIn('"src/pages/billing/**"', self.keeps())
        self.assertIn("src/pages/billing", ctx)
        self.assertEqual(len(self.logged("repair")), 1)

    def test_a_renamed_file_is_followed_through_two_moves(self):
        self.record(lesson(rule="Dates go through one helper.", scope={"tasks": ["date", "dates"]},
                           anchors=["src/utils/date.ts"]))
        self.sh("git", "mv", "src/utils/date.ts", "src/utils/time.ts")
        self.git("commit", "-qm", "rename")
        (self.project.root / "src/lib").mkdir()
        self.sh("git", "mv", "src/utils/time.ts", "src/lib/time.ts")
        Session(self.project).start()
        self.assertIn('"src/lib/time.ts"', self.keeps())

    def test_a_root_anchored_file_that_moved_is_repaired_and_keeps_its_anchor(self):
        self.write("fees.js", "module.exports = 1;\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "fees")
        self.record(lesson(rule="Keep money as integer cents.", scope={"paths": ["/fees.js", "./src/utils/date.ts"]}))
        (self.project.root / "lib").mkdir()
        self.sh("git", "mv", "fees.js", "lib/fees.js")
        Session(self.project).start()
        self.assertIn('"/lib/fees.js"', self.keeps())
        self.assertIn('"./src/utils/date.ts"', self.keeps())  # a glob that did not move is kept as written

    def test_a_command_that_moves_nothing_does_not_look(self):
        s = self.record(PRICING)
        self.sh("git", "mv", "src/pages/pricing", "src/pages/billing")
        self.assertIsNone(s.bash_ok("ls src").context())
        self.assertIn('"src/pages/pricing/**"', self.keeps())

    def test_when_nothing_moved_nothing_is_changed_or_logged(self):
        s = self.record(PRICING)
        before = self.keeps()
        s.bash_ok("mv notes.txt old-notes.txt")
        Session(self.project).start()
        self.assertEqual(self.keeps(), before)
        self.assertEqual(self.logged("repair"), [])


class DeletedAnchors(StaleTest):
    def delete_legacy(self):
        self.sh("git", "rm", "-rq", "src/legacy")

    def legacy(self):
        return lesson(rule="Do not change files in src/legacy/.", scope={"paths": ["src/legacy/**"]},
                      anchors=["src/legacy/old.js"])

    def test_a_deleted_anchor_without_a_rename_marks_the_lesson_stale_and_session_start_says_so(self):
        self.record(self.legacy())
        self.delete_legacy()
        ctx = Session(self.project).start().context()

        self.assertIn('status: "stale"', self.keeps())
        self.assertIn("L-0001", ctx)
        self.assertIn("stale", ctx.lower())
        self.assertIn("src/legacy", ctx)
        (entry,) = self.logged("stale")
        self.assertEqual(entry["id"], "L-0001")

    def test_a_stale_lesson_is_not_applied_and_not_in_the_active_list(self):
        self.record(self.legacy())
        self.delete_legacy()
        s = Session(self.project)
        s.start()
        self.write("src/legacy/new.js", "x\n")  # a path under the glob again, but the lesson stays stale until its anchors are back
        self.assertNotIn("Do not change files in src/legacy/.", self.project.nsit("list").out.split("Stale")[0])
        self.assertIsNone(s.pre_edit("src/legacy/new.js").context())

    def test_nsit_list_shows_the_stale_lesson_apart(self):
        self.record(self.legacy())
        self.delete_legacy()
        Session(self.project).start()
        out = self.listing()
        self.assertIn("Stale", out)
        self.assertIn("L-0001", out)
        self.assertIn("src/legacy", out)

    def test_session_start_keeps_saying_so_until_it_is_dealt_with(self):
        self.record(self.legacy())
        self.delete_legacy()
        Session(self.project).start()
        ctx = Session(self.project).start().context()
        self.assertIn("L-0001", ctx)
        self.assertIn("stale", ctx.lower())
        self.assertEqual(len(self.logged("stale")), 1)  # logged when it went stale, not at each start

    def test_mid_session_a_deletion_through_mv_is_noticed(self):
        s = self.record(self.legacy())
        self.sh("rm", "-rf", "src/legacy")
        # `rm` is not a move, but the next `mv` of anything makes the plugin look again
        s.bash_ok("mv notes.txt other.txt")
        self.assertIn('status: "stale"', self.keeps())

    def test_a_stale_lesson_comes_back_when_its_paths_do(self):
        self.record(self.legacy())
        self.delete_legacy()
        Session(self.project).start()
        self.git("checkout", "-q", "HEAD", "--", "src/legacy")
        ctx = Session(self.project).start().context()
        self.assertIn('status: "active"', self.keeps())
        self.assertIn("apply again", ctx)
        self.assertEqual(len(self.logged("revive")), 1)

    def test_a_stale_lesson_can_be_ended_by_claude(self):
        self.record(self.legacy())
        self.delete_legacy()
        Session(self.project).start()
        r = self.project.nsit("end", "L-0001", "--because", "the legacy folder is gone for good")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = (self.project.store / "lessons" / "archive").glob("*.md")
        self.assertIn("legacy folder is gone", archived.read_text())

    def test_a_bare_name_matches_in_any_folder_so_it_never_goes_stale_but_a_root_anchored_one_does(self):
        self.write("fees.js", "module.exports = 1;\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "fees")
        self.record(lesson(rule="Keep money as integer cents.", scope={"paths": ["fees.js"]}))
        self.record(lesson(rule="Round totals down.", why="the auditors said so",
                           source={"by": "user", "words": "round totals down"}, scope={"paths": ["/fees.js"]}))
        self.sh("git", "rm", "-q", "fees.js")
        Session(self.project).start()
        self.assertIn('status: "active"', self.keeps("L-0001"))
        self.assertIn('status: "stale"', self.keeps("L-0002"))

    def test_a_path_git_never_saw_is_not_called_stale(self):
        """A lesson may name files that are still to be created."""
        self.record(lesson(rule="New code goes in src/next/.", scope={"paths": ["src/next/**"]},
                           anchors=["src/next/index.js"]))
        ctx = Session(self.project).start().context()
        self.assertIn('status: "active"', self.keeps())
        self.assertNotIn("stale", ctx.lower())

    def test_a_lesson_scoped_to_a_bracketed_folder_is_not_stale_while_the_folder_exists(self):
        """#39: `app/[id]/**` is checked from `app`, the folder before the first wildcard."""
        self.write("app/[id]/page.tsx", "export default function Page() {}\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "a route")
        self.record(lesson(rule="Route pages fetch on the server.", scope={"paths": ["app/[id]/**"]}))
        ctx = Session(self.project).start().context()
        self.assertIn('status: "active"', self.keeps())
        self.assertNotIn("stale", (ctx or "").lower())

    def test_a_lesson_with_no_paths_is_never_stale(self):
        self.record(lesson())
        ctx = Session(self.project).start().context()
        self.assertIn('status: "active"', self.keeps())
        self.assertNotIn("stale", ctx.lower())

    def test_a_project_that_is_not_a_git_repository_is_left_alone(self):
        self.record(self.legacy())
        self.sh("rm", "-rf", ".git")
        self.sh("rm", "-rf", "src/legacy")
        ctx = Session(self.project).start().context()
        self.assertIn('status: "active"', self.keeps())
        self.assertNotIn("stale", ctx.lower())


class StaleInstructions(StaleTest):
    def claude_md(self, text):
        self.write("CLAUDE.md", text)
        self.git("add", "-A")
        self.git("commit", "-qm", "claude.md")

    def test_a_claude_md_line_naming_a_moved_path_is_reported_with_its_new_location(self):
        self.claude_md("# Project\n\nDates: use the helper in `src/utils/date.ts`.\n")
        (self.project.root / "src/lib").mkdir()
        self.sh("git", "mv", "src/utils/date.ts", "src/lib/date.ts")
        ctx = Session(self.project).start().context()
        self.assertIn("CLAUDE.md:3", ctx)
        self.assertIn("src/utils/date.ts", ctx)
        self.assertIn("src/lib/date.ts", ctx)

    def test_a_path_in_plain_text_counts_too(self):
        self.claude_md("Dates: use the helper in src/utils/date.ts, not Date directly.\n")
        self.sh("rm", "src/utils/date.ts")
        ctx = Session(self.project).start().context()
        self.assertIn("CLAUDE.md:1", ctx)
        self.assertIn("src/utils/date.ts", ctx)
        self.assertIn("no rename", ctx)

    def test_a_deleted_path_is_reported_as_gone(self):
        self.claude_md("Never edit `src/legacy/old.js`.\n")
        self.sh("git", "rm", "-q", "src/legacy/old.js")
        ctx = Session(self.project).start().context()
        self.assertIn("CLAUDE.md:1", ctx)
        self.assertIn("src/legacy/old.js", ctx)
        self.assertIn("no rename", ctx)

    def test_rules_files_are_scanned_too(self):
        self.write(".claude/rules/dates.md", "Use `src/utils/date.ts` for dates.\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.sh("git", "mv", "src/utils/date.ts", "src/utils/time.ts")
        ctx = Session(self.project).start().context()
        self.assertIn(".claude/rules/dates.md:1", ctx)
        self.assertIn("src/utils/time.ts", ctx)

    def test_paths_that_exist_or_were_never_in_the_project_are_not_reported(self):
        self.claude_md("Use `src/utils/date.ts`, see https://example.com/docs/guide.md, "
                       "and keep client/server apart. Config lives in `config/app.yml`.\n")
        ctx = Session(self.project).start().context()
        self.assertNotIn("CLAUDE.md:1", ctx)

    def test_a_line_is_reported_once_per_session(self):
        self.claude_md("Dates: `src/utils/date.ts`.\n")
        s = Session(self.project)
        s.start()
        self.sh("git", "mv", "src/utils/date.ts", "src/utils/time.ts")
        first = s.bash_ok("git mv src/utils/date.ts src/utils/time.ts").context()
        self.assertIn("CLAUDE.md:1", first)
        self.assertIsNone(s.bash_ok("git mv src/utils/zzz.ts src/utils/yyy.ts").context())

    def test_claude_md_is_only_reported_never_edited(self):
        self.claude_md("Dates: `src/utils/date.ts`.\n")
        self.sh("git", "mv", "src/utils/date.ts", "src/utils/time.ts")
        Session(self.project).start()
        self.assertEqual((self.project.root / "CLAUDE.md").read_text(), "Dates: `src/utils/date.ts`.\n")

    def test_the_report_does_not_copy_the_line(self):
        self.claude_md("Deploy with `scripts/old-deploy.sh` and token ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8 .\n")
        self.write("scripts/old-deploy.sh", "echo\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "script")
        self.sh("git", "rm", "-q", "scripts/old-deploy.sh")
        ctx = Session(self.project).start().context()
        self.assertIn("scripts/old-deploy.sh", ctx)
        self.assertNotIn("ghp_", ctx)


def decision(result):
    """(permissionDecision, reason) of a PreToolUse answer, or (None, None) if the hook said nothing."""
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse", out
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


SPELLINGS = ["scripts/seed_db.sh", "./scripts/seed_db.sh", "bash scripts/seed_db.sh"]


class MovedScripts(StaleTest):
    def setUp(self):
        super().setUp()
        self.write("scripts/seed_db.sh", "echo seed\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "the seed script")
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def move_seed(self):
        self.write("bin/.keep", "")
        self.git("mv", "scripts/seed_db.sh", "bin/seed.sh")

    def test_a_command_running_a_moved_script_is_refused_naming_the_new_path(self):
        self.move_seed()
        for command in SPELLINGS:
            with self.subTest(command=command):
                verdict, reason = decision(self.s.pre_bash(command))
                self.assertEqual(verdict, "deny")
                self.assertIn("bin/seed.sh", reason)

    def test_the_refusal_is_given_again_every_time(self):
        self.move_seed()
        for _ in range(2):
            verdict, reason = decision(self.s.pre_bash("scripts/seed_db.sh"))
            self.assertEqual(verdict, "deny")
            self.assertIn("bin/seed.sh", reason)

    def test_a_script_in_place_is_not_refused(self):
        for command in SPELLINGS:
            with self.subTest(command=command):
                self.assertNotEqual(decision(self.s.pre_bash(command))[0], "deny")

    def test_a_script_never_in_git_is_not_refused(self):
        self.assertNotEqual(decision(self.s.pre_bash("scripts/never_existed.sh"))[0], "deny")

    def test_a_script_deleted_with_git_rm_and_no_rename_is_not_refused(self):
        self.git("rm", "-q", "scripts/seed_db.sh")
        self.assertNotEqual(decision(self.s.pre_bash("scripts/seed_db.sh"))[0], "deny")

    def test_a_plain_mv_that_git_sees_as_a_rename_is_refused_too(self):
        self.write("bin/.keep", "")
        self.sh("mv", "scripts/seed_db.sh", "bin/seed.sh")
        verdict, reason = decision(self.s.pre_bash("scripts/seed_db.sh"))
        self.assertEqual(verdict, "deny")
        self.assertIn("bin/seed.sh", reason)

    def test_the_refusal_does_not_use_up_a_gate_lesson(self):
        data = lesson(rule="Run the seed with make seed, not the script.", why="make sets up the database.",
                      scope={"commands": [r"\bseed_db\b"]})
        self.assertEqual(self.s.add(data, "--distinct").code, 0)
        for f in self.project.lesson_files():
            self.project.set_mode("-".join(f.name.split("-")[:2]), "gate")
        self.move_seed()
        verdict, reason = decision(self.s.pre_bash("scripts/seed_db.sh"))
        self.assertEqual(verdict, "deny")
        self.assertIn("bin/seed.sh", reason)
        self.assertNotIn("make seed", reason)
        self.git("mv", "bin/seed.sh", "scripts/seed_db.sh")  # back in place: the gate is the first refusal now
        verdict, reason = decision(self.s.pre_bash("scripts/seed_db.sh"))
        self.assertEqual(verdict, "deny")
        self.assertIn("make seed", reason)


if __name__ == "__main__":
    unittest.main()
