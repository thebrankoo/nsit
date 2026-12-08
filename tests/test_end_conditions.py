"""Issue #9: a lesson ends when its end condition is met (and not before), moves to lessons/archive/ with the
reason, and is never shown again. Real git, a clock set through NSIT_NOW."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

from harness import PLUGIN, PluginTest, Result, Session, lesson, split_listing

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
BRANCH = "feature/redesign"
PRICING = lesson(rule="Do not change files in src/pages/pricing/.", scope={"paths": ["src/pages/pricing/**"]})


def until(**kw):
    return {**PRICING, "until": kw}


class EndTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.trunk = self.git("rev-parse", "--abbrev-ref", "HEAD").strip()

    def git(self, *args):
        r = subprocess.run(GIT + list(args), cwd=self.project.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout

    def commit_on_branch(self, branch=BRANCH, rel="redesign.txt"):
        """A branch with work of its own, then back on the trunk."""
        self.git("checkout", "-q", "-b", branch)
        (self.project.root / rel).write_text("new pricing page\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "redesign the pricing page")
        self.git("checkout", "-q", self.trunk)

    def record(self, data, session=None):
        s = session or Session(self.project)
        s.start()
        s.say("work on the project")
        r = s.add(data)
        self.assertEqual(r.code, 0, r)
        return s

    def archived(self):
        d = self.project.store / "lessons" / "archive"
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def listing(self):
        """`nsit list` without its Ended section: the lessons that still apply."""
        return split_listing(self.project.nsit("list").out)[0]


class BranchMerged(EndTest):
    def setUp(self):
        super().setUp()
        self.commit_on_branch()

    def test_merging_the_branch_ends_the_lesson_and_archives_it_with_the_merge_as_the_reason(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.assertEqual(self.archived(), [])
        self.git("merge", "-q", "--no-ff", "-m", "Merge the pricing redesign", BRANCH)
        merge = self.git("rev-parse", "--short", "HEAD").strip()

        s2 = Session(self.project)
        ctx = s2.start().context()
        self.assertIn("L-0001", ctx)
        self.assertIn("ended", ctx)
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        text = archived.read_text()
        self.assertIn('status: "ended"', text)
        self.assertIn(merge, text)
        self.assertIn("Merge the pricing redesign", text)
        self.assertIn("Do not change files in src/pages/pricing/.", text)

    def test_an_ended_lesson_is_never_shown_again(self):
        self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("merge", "-q", "--no-ff", "-m", "merge", BRANCH)
        Session(self.project).start()
        s = Session(self.project)
        ctx = s.start().context()
        self.assertNotIn("Do not change files in src/pages/pricing/.", ctx)
        self.assertNotIn("L-0001", ctx)  # reported once, at the session start that noticed
        self.assertEqual(s.read("src/pages/pricing/index.js").out, "")
        self.assertEqual(s.pre_edit("src/pages/pricing/index.js").out, "")
        self.assertNotIn("L-0001", self.listing())

    def test_a_merge_done_through_bash_ends_it_mid_session(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.assertIn("pricing", s.read("src/pages/pricing/index.js").context())
        self.git("merge", "-q", "--no-ff", "-m", "Merge the pricing redesign", BRANCH)
        r = s.bash_ok(f"git merge --no-ff {BRANCH}")
        ctx = r.context()
        self.assertIn("L-0001", ctx)
        self.assertIn("ended", ctx)
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(len(self.archived()), 1)
        self.assertEqual(s.post_tool("Read", {"file_path": str(self.project.root / "src/pages/pricing/b.js")}).out, "")

    def test_a_fast_forward_merge_ends_it_too(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("merge", "-q", "--ff-only", BRANCH)
        self.assertIn("L-0001", s.bash_ok(f"git merge {BRANCH}").context())
        (archived,) = self.archived()
        self.assertIn(BRANCH, archived.read_text())

    def test_pull_and_checkout_check_too(self):
        for command in ("git pull origin main", "git checkout main", "git -C . merge feature/redesign",
                        "cd sub && git merge feature/redesign", "git switch main"):
            with self.subTest(command=command):
                p = self.project
                self.git("checkout", "-q", self.trunk)
                for f in self.archived() + p.lesson_files():
                    f.unlink()
                s = self.record(until(kind="branch_merged", branch=BRANCH), Session(p))
                self.git("merge", "-q", "--no-ff", "-m", "merge", BRANCH)
                self.assertIn("ended", s.bash_ok(command).context() or "", command)
                self.git("reset", "-q", "--hard", "HEAD^")

    def test_not_ended_before_it_is_merged(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        for command in ("git checkout main", f"git checkout {BRANCH}", "git checkout -", "git pull"):
            self.assertEqual(s.bash_ok(command).out, "", command)
        self.assertEqual(self.archived(), [])
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_a_branch_with_no_work_of_its_own_is_not_merged_just_by_existing(self):
        self.git("branch", "just-created")
        s = self.record(until(kind="branch_merged", branch="just-created"))
        self.assertEqual(s.bash_ok("git checkout main").out, "")
        self.assertEqual(Session(self.project).start().context().count("ended"), 0)
        self.assertEqual(self.archived(), [])

    def test_the_branch_deleted_after_the_merge_still_ends_it(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("merge", "-q", "--no-ff", "-m", f"Merge branch '{BRANCH}'", BRANCH)
        self.git("branch", "-q", "-d", BRANCH)
        self.assertIn("L-0001", s.bash_ok(f"git branch -d {BRANCH}; git merge {BRANCH}").context())

    def test_other_commands_do_not_check(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("merge", "-q", "--no-ff", "-m", "merge", BRANCH)
        self.assertEqual(s.bash_ok("ls -la").out, "")
        self.assertEqual(s.bash_ok("git status").out, "")
        self.assertEqual(self.archived(), [])  # the next session start, or a merge/pull/checkout, notices

    def test_a_branch_that_is_already_merged_is_refused(self):
        self.git("merge", "-q", "--no-ff", "-m", "merge", BRANCH)
        s = Session(self.project)
        s.start()
        s.say("go")
        r = s.add(until(kind="branch_merged", branch=BRANCH))
        self.assertEqual(r.code, 2, r)
        self.assertIn("already", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_branch_that_does_not_exist_yet_waits(self):
        s = self.record(until(kind="branch_merged", branch="feature/later"))
        self.assertEqual(s.bash_ok("git checkout main").out, "")
        self.assertEqual(len(self.project.lesson_files()), 1)


    def test_a_branch_made_after_the_lesson_is_not_merged_just_by_existing(self):
        s = self.record(until(kind="branch_merged", branch="feature/later"))
        self.git("checkout", "-q", "-b", "feature/later")
        self.assertEqual(s.bash_ok("git checkout -b feature/later").out, "")
        self.git("checkout", "-q", self.trunk)
        self.assertEqual(s.bash_ok("git checkout main").out, "")
        self.assertEqual(self.archived(), [])
        self.git("checkout", "-q", "feature/later")
        (self.project.root / "later.txt").write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "work")
        self.git("checkout", "-q", self.trunk)
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'feature/later'", "feature/later")
        self.assertIn("L-0001", s.bash_ok("git merge feature/later").context())


class MergedIntoTheMainLine(EndTest):
    """Issue #63: branch_merged means merged into the project's main line, not only into the checked-out branch."""

    def setUp(self):
        super().setUp()
        self.commit_on_branch()

    def work_branch(self, name="work"):
        self.git("checkout", "-q", "-b", name)
        return name

    def merge_in_a_worktree(self, into, branch=BRANCH):
        """Merge `branch` into `into` from a separate worktree, leaving the checked-out branch alone."""
        parent = tempfile.mkdtemp(prefix="nsit-wt-")
        self.addCleanup(shutil.rmtree, parent, True)
        d = f"{parent}/wt"
        self.git("worktree", "add", "-q", d, into)
        r = subprocess.run(GIT + ["merge", "-q", "--no-ff", "-m", "Merge the pricing redesign", branch],
                           cwd=d, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        merge = subprocess.run(["git", "-C", d, "rev-parse", "--short", "HEAD"], capture_output=True,
                               text=True).stdout.strip()
        self.git("worktree", "remove", "--force", d)
        return merge

    def assertEnds(self, s, command="git checkout work"):
        self.assertIn("L-0001", s.bash_ok(command).context())
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        return archived.read_text()

    def test_a_merge_into_main_made_in_another_worktree_ends_it_while_another_branch_is_checked_out(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        merge = self.merge_in_a_worktree(self.trunk)
        ctx = Session(self.project).start().context()
        self.assertIn("L-0001", ctx)
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        self.assertIn(merge, archived.read_text())

    def test_a_merge_made_by_checking_out_main_and_back_ends_it(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.git("checkout", "-q", self.trunk)
        self.git("merge", "-q", "--no-ff", "-m", "Merge the pricing redesign", BRANCH)
        merge = self.git("rev-parse", "--short", "HEAD").strip()
        self.git("checkout", "-q", "work")
        self.assertIn(merge, self.assertEnds(s))

    def test_a_fast_forward_of_main_ends_it_while_another_branch_is_checked_out(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.git("branch", "-f", self.trunk, BRANCH)  # main fast-forwarded to the branch's tip
        tip = self.git("rev-parse", "--short", self.trunk).strip()
        text = self.assertEnds(s)
        self.assertIn("the main line", text)
        self.assertIn(tip, text)

    def test_a_merge_into_another_feature_branch_only_does_not_end_it(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("branch", "other-feature", self.trunk)
        self.work_branch()
        self.merge_in_a_worktree("other-feature")
        self.assertEqual(s.bash_ok("git checkout work").out, "")
        self.assertEqual(Session(self.project).start().context().count("ended"), 0)
        self.assertEqual(self.archived(), [])
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_a_branch_already_merged_into_main_is_refused_while_another_branch_is_checked_out(self):
        self.git("merge", "-q", "--no-ff", "-m", "merge", BRANCH)
        self.work_branch()
        s = Session(self.project)
        s.start()
        s.say("go")
        r = s.add(until(kind="branch_merged", branch=BRANCH))
        self.assertEqual(r.code, 2, r)
        self.assertIn("already", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_main_is_the_main_line_when_master_exists_too(self):
        self.git("branch", "master", self.trunk)
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.merge_in_a_worktree("master")  # merged into master only: the first that exists is main
        self.assertEqual(s.bash_ok("git checkout work").out, "")
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_a_repo_with_only_master_is_read_too(self):
        self.git("branch", "-m", self.trunk, "master")
        self.trunk = "master"
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.merge_in_a_worktree("master")
        self.assertEnds(s)

    def test_a_repo_with_only_origin_head_is_read_too(self):
        self.git("branch", "-m", self.trunk, "trunk")
        self.trunk = "trunk"
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.merge_in_a_worktree("trunk")
        # the remote's main line, as a clone has it: refs/remotes/origin/HEAD -> origin/trunk; no local main or master
        self.git("update-ref", "refs/remotes/origin/trunk", "trunk")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.git("branch", "-m", "trunk", "gone")  # no local branch is main or master
        self.assertEnds(s)

    def test_a_detached_head_does_not_error_and_still_sees_main(self):
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.git("checkout", "-q", "--detach")
        self.assertEqual(s.bash_ok("git checkout --detach").out, "")
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.merge_in_a_worktree(self.trunk)
        self.assertEnds(s, "git checkout --detach")

    def test_no_main_line_to_find_behaves_as_before(self):
        self.git("branch", "-m", self.trunk, "develop")
        self.trunk = "develop"
        s = self.record(until(kind="branch_merged", branch=BRANCH))
        self.work_branch()
        self.merge_in_a_worktree("develop")
        self.assertEqual(s.bash_ok("git checkout work").out, "")  # develop is not a main line we know of
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.git("checkout", "-q", "develop")
        self.assertIn("L-0001", s.bash_ok("git checkout develop").context())



# Issue #24: the hook dispatcher's own entry point, run with ending._git wrapped so the git commands an end check
# runs can be seen. This is the one place this file looks inside the plugin; what ends is checked from outside.
GIT_COUNTER = """
import json, sys
sys.path.insert(0, sys.argv[1])
from nsit import ending, hooks
calls = []
real = ending._git
def counting(root, *args):
    calls.append(list(args))
    return real(root, *args)
ending._git = counting
hooks.main(sys.stdin, sys.stdout)
sys.stderr.write("GIT=" + json.dumps(calls))
"""


class OneGitSnapshot(EndTest):
    BRANCHES = ("feature/one", "feature/two", "feature/three")

    def setUp(self):
        super().setUp()
        self.calls = None
        self.project.hook = self.counting_hook

    def counting_hook(self, payload, env=None):
        env = env or self.project.env(CLAUDE_PROJECT_DIR=str(self.project.root), CLAUDE_PLUGIN_ROOT=str(PLUGIN))
        proc = subprocess.run([sys.executable, "-I", "-c", GIT_COUNTER, str(PLUGIN / "lib")],
                              input=json.dumps(payload), capture_output=True, text=True, cwd=self.project.root,
                              env=env, timeout=20)
        self.assertIn("GIT=", proc.stderr, proc)
        self.calls = json.loads(proc.stderr.rsplit("GIT=", 1)[1])
        return Result(proc)

    def merge_logs(self):
        return [c for c in self.calls if c[:2] == ["log", "--merges"]]

    def record_each(self, conditions):
        s = Session(self.project)
        s.start()
        s.say("work on the project")
        for i, condition in enumerate(conditions):
            r = s.add(lesson(rule=f"Rule number {i} is kept.", scope={"paths": [f"src/area{i}/**"]},
                             until=condition), "--distinct")
            self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), len(conditions))

    def merge(self, branch, date=None, message=None):
        env = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}
        message = message or f"Merge branch '{branch}'"
        r = subprocess.run(GIT + ["merge", "-q", "--no-ff", "-m", message, branch],
                           cwd=self.project.root, capture_output=True, text=True, env={**self.project.env(), **env})
        self.assertEqual(r.returncode, 0, r)

    def test_three_branch_merged_lessons_read_the_merge_log_once(self):
        for i, b in enumerate(self.BRANCHES):
            self.commit_on_branch(b, f"work{i}.txt")
        self.record_each([dict(kind="branch_merged", branch=b) for b in self.BRANCHES])
        for b in self.BRANCHES:
            self.merge(b)
        ctx = Session(self.project).start().context()
        self.assertEqual(len(self.merge_logs()), 1, self.calls)
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(len(self.archived()), 3)
        for n in ("L-0001", "L-0002", "L-0003"):
            self.assertIn(n, ctx)

    def test_a_check_with_no_branch_merged_lessons_runs_no_git_command(self):
        self.record_each([dict(kind="date", date="2027-01-01"), dict(kind="path_exists", path="docs/done.md"),
                          dict(kind="text", text="the redesign has shipped")])
        Session(self.project).start()
        self.assertEqual(self.calls, [])
        s = Session(self.project)
        s.start()
        self.assertEqual(s.bash_ok("git checkout main").out, "")
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.project.lesson_files()), 3)

    # Lessons here are recorded at FIXED_NOW, 2026-12-05T10:00:00Z; the merge log looks back 30 days before that.

    def test_a_merge_inside_the_window_before_the_lesson_time_still_ends_it(self):
        self.commit_on_branch("old-work", "old.txt")  # long ago, a merge whose message names the branch
        self.merge("old-work", "2026-10-01T10:00:00 +0000", message="Merge branch 'feature/one'")
        self.commit_on_branch("feature/one", "one.txt")
        self.record_each([dict(kind="branch_merged", branch="feature/one")])  # the old merge is outside the window
        Session(self.project).start()
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.merge("feature/one", "2026-11-20T10:00:00 +0000")  # a clock behind, or committed elsewhere and pulled
        merge = self.git("rev-parse", "--short", "HEAD").strip()
        self.assertIn("L-0001", Session(self.project).start().context())
        (log,) = self.merge_logs()
        self.assertTrue(any(arg.startswith("--since=") for arg in log), log)
        (archived,) = self.archived()
        self.assertIn(f"merged in {merge}", archived.read_text())

    def check_without_a_usable_time(self, damage):
        """One of two branch_merged lessons loses its source.time; both still end on merges from long before."""
        for branch, rel in (("feature/one", "one.txt"), ("feature/two", "two.txt")):
            self.commit_on_branch(branch, rel)
        self.record_each([dict(kind="branch_merged", branch=b) for b in ("feature/one", "feature/two")])
        path = self.project.lesson_files()[0]
        lines = path.read_text().splitlines(keepends=True)
        i = next(n for n, line in enumerate(lines) if line.startswith("source:"))
        source = json.loads(lines[i].partition(":")[2])
        damage(source)
        lines[i] = "source: " + json.dumps(source) + "\n"
        path.write_text("".join(lines))
        for b in ("feature/one", "feature/two"):
            self.merge(b, "2020-01-01T10:00:00 +0000")
        ctx = Session(self.project).start().context()
        self.assertIn("L-0001", ctx)
        self.assertIn("L-0002", ctx)
        self.assertEqual(self.project.lesson_files(), [])
        (log,) = self.merge_logs()
        self.assertFalse(any(arg.startswith("--since") for arg in log), log)

    def test_a_lesson_with_no_time_still_ends_on_a_merge(self):
        self.check_without_a_usable_time(lambda source: source.pop("time"))

    def test_a_lesson_with_an_unreadable_time_still_ends_on_a_merge(self):
        self.check_without_a_usable_time(lambda source: source.update(time="last Tuesday"))


class ClockAndPaths(EndTest):
    def test_a_date_ends_the_lesson_on_that_day_and_not_before(self):
        self.record(until(kind="date", date="2026-12-24"))
        self.project.env_extra["NSIT_NOW"] = "2026-12-23T23:59:59Z"
        ctx = Session(self.project).start().context()
        self.assertNotIn("L-0001 ended", ctx)
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.project.env_extra["NSIT_NOW"] = "2026-12-24T00:00:00Z"
        s = Session(self.project)
        ctx = s.start().context()
        self.assertIn("L-0001", ctx)
        self.assertIn("2026-12-24", self.archived()[0].read_text())
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_date_is_checked_mid_session_after_a_pull(self):
        s = self.record(until(kind="date", date="2026-12-24"))
        self.assertEqual(s.bash_ok("git pull").out, "")
        self.project.env_extra["NSIT_NOW"] = "2026-12-25T08:00:00Z"
        self.assertIn("L-0001", s.bash_ok("git pull").context())

    def test_a_date_that_has_passed_is_refused(self):
        s = Session(self.project)
        s.start()
        s.say("go")
        r = s.add(until(kind="date", date="2026-12-01"))
        self.assertEqual(r.code, 2, r)
        self.assertIn("already", r.err)
        r = s.add(until(kind="date", date="2026-2-1"))  # unpadded: still a day long past
        self.assertEqual(r.code, 2, r)
        self.assertIn("already", r.err)

    def test_a_day_without_zero_padding_is_stored_zero_padded(self):
        self.record(until(kind="date", date="2027-3-4"))
        self.assertEqual(self.project.field("L-0001", "until"), {"kind": "date", "date": "2027-03-04"})

    def test_a_lesson_saved_with_an_unpadded_day_still_ends_on_that_day(self):
        self.record(until(kind="date", date="2026-12-25"))
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace('"2026-12-25"', '"2026-12-5"'))  # as written before the fix
        self.project.env_extra["NSIT_NOW"] = "2026-12-04T23:59:59Z"
        self.assertNotIn("L-0001 ended", Session(self.project).start().context())
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.project.env_extra["NSIT_NOW"] = "2026-12-05T00:00:00Z"
        self.assertIn("L-0001", Session(self.project).start().context())
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_date_that_is_not_a_date_is_refused(self):
        s = Session(self.project)
        s.start()
        s.say("go")
        for bad in ("next week", "2026-13-40", "2026-13-01", "2026-12-32", "24/12/2026", ""):
            r = s.add(until(kind="date", date=bad))
            self.assertEqual(r.code, 2, (bad, r))
            self.assertIn("YYYY-MM-DD", r.err)

    def test_path_exists_ends_when_the_path_appears(self):
        s = self.record(until(kind="path_exists", path="docs/migration-done.md"))
        self.assertEqual(s.bash_ok("git checkout main").out, "")
        self.assertEqual(Session(self.project).start().context().count("L-0001"), 0)
        (self.project.root / "docs").mkdir()
        (self.project.root / "docs" / "migration-done.md").write_text("done\n")
        self.assertIn("L-0001", s.bash_ok("git checkout main").context())
        self.assertIn("docs/migration-done.md", self.archived()[0].read_text())

    def test_path_missing_ends_when_the_path_is_gone(self):
        (self.project.root / "legacy").mkdir()
        (self.project.root / "legacy" / "old.js").write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "legacy")
        self.record(until(kind="path_missing", path="legacy"))
        self.assertEqual(Session(self.project).start().context().count("L-0001"), 0)
        self.git("rm", "-rq", "legacy")
        self.git("commit", "-qm", "remove legacy")
        ctx = Session(self.project).start().context()
        self.assertIn("L-0001", ctx)
        self.assertEqual(len(self.archived()), 1)

    def test_a_path_condition_that_already_holds_is_refused(self):
        s = Session(self.project)
        s.start()
        s.say("go")
        self.assertEqual(s.add(until(kind="path_exists", path="README.md")).code, 2)
        self.assertEqual(s.add(until(kind="path_missing", path="nope.txt")).code, 2)

    def test_a_path_outside_the_project_is_refused(self):
        s = Session(self.project)
        s.start()
        s.say("go")
        for bad in ("/etc/hosts", "../outside", "a/../../b"):
            r = s.add(until(kind="path_exists", path=bad))
            self.assertEqual(r.code, 2, (bad, r))
            self.assertIn("inside the project", r.err)

    def test_missing_fields_and_unknown_keys_are_refused_with_the_fix(self):
        s = Session(self.project)
        s.start()
        s.say("go")
        for bad, hint in ((dict(kind="date"), "date"), (dict(kind="branch_merged"), "branch"),
                          (dict(kind="path_exists"), "path"), (dict(kind="text"), "text"),
                          (dict(kind="date", date="2027-01-01", colour="red"), "colour"),
                          (dict(kind="branch_merged", branch="--upload-pack=x"), "branch")):
            r = s.add(until(**bad))
            self.assertEqual(r.code, 2, (bad, r))
            self.assertIn(hint, r.err)
        self.assertEqual(self.project.lesson_files(), [])


class TextCondition(EndTest):
    TEXT = dict(kind="text", text="the pricing redesign has shipped")

    def test_the_condition_is_shown_with_the_lesson_and_how_to_end_it(self):
        self.record(lesson(rule="Always run the migration check.", scope={"always": True},
                           until=self.TEXT))
        ctx = Session(self.project).start().context()
        line = next(l for l in ctx.splitlines() if "[L-0001]" in l)
        self.assertIn("the pricing redesign has shipped", line)
        self.assertLessEqual(len(line), 160)
        self.assertIn("nsit end", ctx)

    def test_nsit_end_archives_it_with_the_reason(self):
        s = self.record(until(**self.TEXT))
        r = s.p.nsit("end", "L-0001", "--because", "the redesign shipped on the 5th")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        text = archived.read_text()
        self.assertIn('status: "ended"', text)
        self.assertIn("the redesign shipped on the 5th", text)
        self.assertEqual(s.read("src/pages/pricing/a.js").out, "")
        self.assertNotIn("L-0001", self.listing())
        ended = [e for e in self.project.log() if e["action"] == "end"]
        self.assertEqual(ended[0]["id"], "L-0001")
        self.assertIn("redesign shipped", ended[0]["reason"])

    def test_the_hook_approves_nsit_end_without_asking(self):
        s = self.record(until(**self.TEXT))
        r = s.pre_bash('nsit end L-0001 --because "the redesign shipped"')
        self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_a_text_condition_never_ends_by_itself(self):
        s = self.record(until(**self.TEXT))
        s.bash_ok("git checkout main")
        Session(self.project).start()
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_nsit_end_needs_a_reason_and_a_lesson(self):
        s = self.record(until(**self.TEXT))
        r = s.p.nsit("end", "L-0001")
        self.assertEqual(r.code, 2)
        self.assertIn("--because", r.err)
        r = s.p.nsit("end", "L-0099", "--because", "x")
        self.assertEqual(r.code, 2)
        self.assertIn("L-0099", r.err)
        self.assertIn("nsit list", r.err)
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_a_secret_in_the_reason_is_not_kept(self):
        s = self.record(until(**self.TEXT))
        key = "sk-" + "ant-api03-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        r = s.p.nsit("end", "L-0001", "--because", f"shipped, key {key}")
        self.assertEqual(r.code, 0, r)
        self.assertNotIn(key, self.archived()[0].read_text())
        self.assertNotIn(key, (self.project.store / "log.jsonl").read_text())

    def test_a_lesson_with_no_condition_can_be_ended_by_hand_too(self):
        s = self.record(lesson())
        self.assertEqual(s.p.nsit("end", "L-0001", "--because", "the person withdrew it").code, 0)
        self.assertEqual(len(self.archived()), 1)

    def test_ids_are_not_reused_after_a_lesson_ends(self):
        s = self.record(until(**self.TEXT))
        s.p.nsit("end", "L-0001", "--because", "done")
        r = s.add(lesson(rule="Another rule."))
        self.assertIn("L-0002", r.out)


if __name__ == "__main__":
    unittest.main()
