"""Issue #42 (ADR 0011): nsit never reads, writes or deletes through a symlink in its store. If `.claude`,
`.claude/nsit` or anything inside the store is a symlink, nsit is off for that run: session start says so and
names the links, every other hook is silent, `nsit` commands fail with the same message, and the judge writes
nothing.

Seams: the hook dispatcher (payload in, stdout out), the `nsit` CLI, and the background judge (a fake command
through NSIT_JUDGE). Each test checks that a folder next to the project, a temp HOME and a folder inside the
project that a link may point at are byte-for-byte unchanged.
"""
import json
import os
import shutil
import time
from pathlib import Path

from harness import PluginTest, Project, Session, lesson

# Where a committed symlink can sit, relative to the project, and whether it stands for a folder.
LOCATIONS = [
    (".claude", True),
    (".claude/nsit", True),
    (".claude/nsit/.state", True),
    (".claude/nsit/log.jsonl", False),
    (".claude/nsit/.gitignore", False),
    (".claude/nsit/.gitattributes", False),
    (".claude/nsit/lessons", True),
    (".claude/nsit/lessons/archive", True),
    (".claude/nsit/drafts", True),
    (".claude/nsit/lessons/L-0001-keep-money-amounts-as-integer-cents.md.tmp", False),
    (".claude/nsit/.state/turn.json", False),
    (".claude/nsit/.state/shown.lock", False),
    (".claude/nsit/lessons/L-0001-keep-money-amounts-as-integer-cents.md", False),
]
TARGETS = ("outside", "inside", "dangling")


def snapshot(folder):
    """Every path under `folder` (links not followed) with its type and bytes."""
    seen = {}
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = str(p.relative_to(folder))
            if p.is_symlink():
                seen[rel] = ("link", os.readlink(p))
            elif p.is_dir():
                seen[rel] = ("dir", None)
            else:
                seen[rel] = ("file", p.read_bytes())
    return seen


class StoreSymlinks(PluginTest):
    def setUp(self):
        super().setUp()
        self.use(self.project)

    def use(self, project):
        """Put a victim folder next to `project`, a temp HOME, and a folder inside it; remember their bytes."""
        self.project = project
        tmp = project.root.parent
        self.victim = tmp / "victim"
        (self.victim / "keep").mkdir(parents=True)
        (self.victim / "keep" / "a.txt").write_text("precious\n")
        (self.victim / "rc").write_text("export X=1\n")
        self.home = tmp / "home"
        self.home.mkdir()
        (self.home / ".zshrc").write_text("export Y=2\n")
        self.inside = project.root / "inside"
        self.inside.mkdir()
        (self.inside / "f.txt").write_text("committed\n")
        project.env_extra["HOME"] = str(self.home)
        self.before = self.outside()

    def outside(self):
        return snapshot(self.victim), snapshot(self.home), snapshot(self.inside)

    def assertOutsideUnchanged(self, msg=None):
        self.assertEqual(self.outside(), self.before, msg)

    def link(self, rel, target):
        """Make `rel` (relative to the project) a symlink to `target`, replacing whatever is there."""
        path = self.project.root / rel
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)
        return path

    def target(self, kind, folder):
        if kind == "outside":
            return self.victim if folder else self.victim / "rc"
        if kind == "inside":
            return self.inside if folder else self.inside / "f.txt"
        return self.victim / "not-there"

    # --- the whole surface ----------------------------------------------------------------------------

    def test_no_hook_or_command_reads_or_writes_through_a_link_in_the_store(self):
        for rel, folder in LOCATIONS:
            for kind in TARGETS:
                with self.subTest(link=rel, target=kind):
                    self.use(Project.make(self))
                    s = Session(self.project)
                    s.start()
                    self.assertEqual(s.add(lesson()).code, 0)  # a lesson, so `end` and the hooks have work
                    self.link(rel, self.target(kind, folder))
                    self.before = self.outside()
                    self.run_everything(s, rel)
                    self.assertOutsideUnchanged()

    def run_everything(self, s, rel):
        for source in ("startup", "resume", "clear", "compact"):
            r = s.start(source)
            self.assertEqual((r.code, r.err), (0, ""), source)
            self.assertIn("nsit is off", r.context() or "", source)
            self.assertIn(rel, r.context(), source)
            self.assertNotIn("integer cents", r.context(), "no lessons while nsit is off")
        hooks = [
            lambda: s.say("from now on we keep money as integer cents"),
            lambda: s.pre_bash("git push --no-verify"),
            lambda: s.bash_failed("npm test"),
            lambda: s.bash_ok("pnpm test"),
            lambda: s.pre_edit("src/billing/fees.js"),
            lambda: s.read("src/billing/fees.js"),
            lambda: s.subagent_start(),
            lambda: s.pre_compact(),
            lambda: s.stop(),
        ]
        for run in hooks:
            r = run()
            self.assertEqual((r.code, r.out, r.err), (0, "", ""), "every other hook is silent")
        for args, stdin in ((("add",), json.dumps(lesson(rule="Use pnpm, never npm."))), (("list",), ""),
                            (("skip", "--reason", "one-off"), ""), (("end", "L-0001", "--because", "done"), ""),
                            (("discard", "D-1"), ""), (("fix-instructions",), "")):
            r = self.project.nsit(*args, stdin=stdin)
            self.assertNotEqual(r.code, 0, (args, r))
            self.assertIn("nsit is off", r.err, args)
            self.assertIn(rel, r.err, args)

    # --- one case each, readable on its own ----------------------------------------------------------

    def test_a_linked_state_folder_is_left_alone_at_session_start(self):
        self.link(".claude/nsit/.state", self.victim)
        r = Session(self.project).start()
        self.assertEqual(r.code, 0, r.err)
        self.assertOutsideUnchanged()
        self.assertIn("nsit is off", r.context())
        self.assertIn(".claude/nsit/.state", r.context())

    def test_the_message_names_every_link_and_asks_claude_to_leave_them(self):
        self.link(".claude/nsit/log.jsonl", self.victim / "rc")
        self.link(".claude/nsit/drafts", self.victim)
        text = Session(self.project).start().context()
        self.assertIn("`.claude/nsit/drafts`", text)
        self.assertIn("`.claude/nsit/log.jsonl`", text)
        self.assertIn("Tell the person", text)
        self.assertIn("Do not remove the link yourself", text)
        self.assertIn("new session", text)

    def judge_then(self, between):
        """Start a slow fake judge, run `between` while it thinks, then wait until it has answered and had time to
        write its verdict."""
        done = self.project.root.parent / "judge-answered"
        self.project.env_extra["NSIT_JUDGE"] = f"sleep 1; echo LESSON; touch '{done}'"
        s = Session(self.project)
        s.start()
        s.say("the staging box resets every night. anyway, list the seed files")
        between()
        deadline = time.monotonic() + 10
        while not done.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(done.exists(), "the fake judge never ran")
        time.sleep(0.5)  # the judge writes its verdict right after the command answers

    def test_the_judge_writes_nothing_through_a_link_made_while_it_ran(self):
        def swap_state_for_a_link():
            (self.project.store / ".state").rename(self.project.root.parent / "moved-state")
            self.link(".claude/nsit/.state", self.victim)
        self.judge_then(swap_state_for_a_link)
        self.assertOutsideUnchanged()
        self.assertEqual(list((self.project.root.parent / "moved-state").glob("judge-*.json")), [])

    def test_the_same_judge_writes_its_verdict_when_there_is_no_link(self):
        """The control for the test above: the slow judge does write, so writing nothing there is the link check."""
        self.judge_then(lambda: None)
        self.assertEqual(len(self.project.verdict_files()), 1)

    def test_many_links_are_named_up_to_twenty(self):
        for n in range(25):
            self.link(f".claude/nsit/lessons/L-{n:04d}-x.md", self.victim / "rc")
        text = Session(self.project).start().context()
        self.assertIn("`.claude/nsit/lessons/L-0019-x.md`", text)
        self.assertNotIn("L-0020-x.md", text)
        self.assertIn("and 5 more", text)
        self.assertOutsideUnchanged()

    def test_nsit_works_again_once_the_link_is_removed(self):
        self.link(".claude/nsit/log.jsonl", self.victim / "rc")
        self.assertNotEqual(self.project.nsit("add", stdin=json.dumps(lesson())).code, 0)
        (self.project.store / "log.jsonl").unlink()
        self.assertEqual(self.project.nsit("add", stdin=json.dumps(lesson())).code, 0)
        self.assertIn("integer cents", Session(self.project).start().context())
        self.assertOutsideUnchanged()

    def test_a_store_without_links_is_used_as_before(self):
        s = Session(self.project)
        s.start()
        self.assertEqual(s.add(lesson()).code, 0)
        self.assertIn("integer cents", s.start().context())
        self.assertNotIn("nsit is off", s.start().context())
