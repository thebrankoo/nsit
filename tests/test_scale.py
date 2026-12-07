"""Issue #28: scale and token consumption. Hooks run with a 10 s timeout (hooks/hooks.json) on every prompt and
tool call, and whatever they print goes into Claude's context. So, at any ledger size:

- every hook answers well inside its timeout (spec story 78: hooks stay fast);
- what a hook adds to Claude's context stays bounded: the session-start digest within 8 lines and 1,500
  characters, an injection within 5 lessons of one short line each (stories 23, 27, 28);
- a lesson of any length, and a prompt of any length, costs no more context than a short one;
- the model check's prompt stays bounded whatever the message and however many remarks were skipped.

Ledgers are seeded by copying a lesson file `nsit add` wrote and changing its frontmatter, the way a person editing
the files by hand would: the file format is the interface, so this stays black-box and fast. Sizes: SMALL (5),
LARGE (300) and VERY_LARGE (3000) lessons.

Time limits are loose on purpose (a fraction of the 10 s timeout, not a benchmark); `tests/measure_scale.py` prints
the measured times and sizes."""
import json
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from harness import Project, Session, lesson

SMALL, LARGE, VERY_LARGE = 5, 300, 3000
HOOK_TIMEOUT = 10.0
START_BUDGET_S = HOOK_TIMEOUT / 2   # session start reads, cleans and checks every lesson
HOOK_BUDGET_S = HOOK_TIMEOUT / 5    # every other hook
LINE_MAX = 160                      # one lesson line
DIGEST_CHARS, DIGEST_LINES = 1500, 8
INJECT_MAX = 5
INJECTION_CHARS = INJECT_MAX * (LINE_MAX + 1) + 200  # five lines and a header


def seed(project, n):
    """`n` active lessons in the project's ledger, a mix like a real one: a tenth always-on, four tenths scoped to
    a folder (src/mod<k>/, fifty folders), three tenths to a task (keywords task<i> and topic<k>, twenty topics), two
    tenths to a command (`make t<i>`). Folder lessons are a quarter each remind, remind, gate and block."""
    s = Session(project)
    s.start()
    s.say("seed the ledger")
    r = s.add(lesson(rule="Template.", scope={"paths": ["src/template/**"]}))
    assert r.code == 0, r
    (template,) = project.lesson_files()
    head = template.read_text().split("\n---\n", 1)[0].splitlines()[1:]
    fm = {k: json.loads(v) for k, _, v in (line.partition(":") for line in head)}
    template.unlink()
    for i in range(1, n + 1):
        kind = i % 10
        f = dict(fm, id=f"L-{i:04d}", rule=f"Rule {i} says word{i} and alpha{i} beta{i} must hold.",
                 why=f"Reason {i} for word{i}.", mode="remind",
                 scope={"paths": [], "commands": [], "tasks": []})
        if 1 <= kind <= 4:
            f["scope"]["paths"] = [f"src/mod{i % 50}/**"]
            f["mode"] = ("remind", "remind", "gate", "block")[i % 4]
        elif 5 <= kind <= 7:
            f["scope"]["tasks"] = [f"task{i}", f"topic{i % 20}"]
        elif kind >= 8:
            f["scope"]["commands"] = [rf"^make t{i}\b"]
        lines = ["---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in f.items()), "---", ""]
        (project.store / "lessons" / f"L-{i:04d}-rule-{i}.md").write_text("\n".join(lines))
    Session(project).start()  # writes each lesson's body once, as the first session after a hand edit would


class _Holder(unittest.TestCase):
    def runTest(self):
        pass


class Ledger:
    """A seeded project shared by the tests of one class (seeding 3000 lessons once, not per test)."""

    def __init__(self, n):
        self._holder = _Holder()
        self.project = Project.make(self._holder)
        seed(self.project, n)

    def close(self):
        self._holder.doCleanups()


def timed(fn):
    t0 = time.monotonic()
    r = fn()
    return time.monotonic() - t0, r


def lesson_lines(text):
    return [line for line in (text or "").splitlines() if line.startswith("- [L-")]


class LedgerSizes(unittest.TestCase):
    """The same moments at three ledger sizes: fast, and the context they add does not grow with the ledger."""

    @classmethod
    def setUpClass(cls):
        cls.ledgers = {n: Ledger(n) for n in (SMALL, LARGE, VERY_LARGE)}

    @classmethod
    def tearDownClass(cls):
        for ledger in cls.ledgers.values():
            ledger.close()

    def each(self):
        """(size, project) for each ledger; each test runs its body once per size, in a subTest."""
        return [(n, ledger.project) for n, ledger in self.ledgers.items()]

    def test_session_start_is_fast_and_its_digest_stays_within_8_lines_and_1500_characters(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                dt, r = timed(lambda: Session(p).start())
                self.assertEqual(r.code, 0, r)
                self.assertLess(dt, START_BUDGET_S)
                ctx = r.context()
                self.assertLessEqual(len(ctx), DIGEST_CHARS, ctx)
                self.assertLessEqual(len(ctx.splitlines()), DIGEST_LINES, ctx)
                if n // 10 > DIGEST_LINES:
                    self.assertIn("more always-on lessons", ctx)

    def test_a_starting_subagent_gets_the_same_bounded_digest(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                dt, r = timed(lambda: s.subagent_start())
                self.assertLess(dt, HOOK_BUDGET_S)
                ctx = r.context() or ""  # nothing at all when no lesson is always-on
                self.assertLessEqual(len(ctx), DIGEST_CHARS)
                self.assertLessEqual(len(ctx.splitlines()), DIGEST_LINES)

    def test_a_message_brings_up_at_most_five_task_lessons_quickly(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                dt, r = timed(lambda: s.say("work on topic5 and topic7 today"))
                self.assertLess(dt, HOOK_BUDGET_S)
                ctx = r.context()
                self.assertIsNotNone(ctx)
                self.assertLessEqual(len(lesson_lines(ctx)), INJECT_MAX)
                self.assertLessEqual(len(ctx), INJECTION_CHARS)
                dt, r = timed(lambda: s.say("please look at the code"))
                self.assertLess(dt, HOOK_BUDGET_S)
                self.assertEqual(r.out, "")  # nothing for a message that matches nothing, however big the ledger

    def test_a_read_brings_up_at_most_five_folder_lessons_quickly(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                s.say("go")
                dt, r = timed(lambda: s.read("src/mod4/a.js"))
                self.assertLess(dt, HOOK_BUDGET_S)
                ctx = r.context()
                self.assertLessEqual(len(lesson_lines(ctx)), INJECT_MAX)
                self.assertLessEqual(len(ctx), INJECTION_CHARS)
                self.assertEqual(s.read("docs/readme.md").out, "")

    def test_edits_and_commands_outside_every_scope_cost_nothing_and_are_quick(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                s.say("go")
                for label, call in (("edit", lambda: s.pre_edit("docs/guide.md")),
                                    ("command", lambda: s.pre_bash("ls -la")),
                                    ("after a command", lambda: s.bash_ok("ls -la")),
                                    ("after an edit", lambda: s.post_edit("docs/guide.md")),
                                    ("stop", lambda: s.stop())):
                    with self.subTest(moment=label):
                        dt, r = timed(call)
                        self.assertLess(dt, HOOK_BUDGET_S)
                        self.assertEqual(r.out, "")

    def test_a_failing_command_shows_at_most_five_lessons_quickly(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                s.say("go")
                dt, r = timed(lambda: s.bash_failed("make t8", "Exit code 2\nmake: *** No rule"))
                self.assertLess(dt, HOOK_BUDGET_S)
                self.assertLessEqual(len(lesson_lines(r.context())), INJECT_MAX)

    def test_a_git_merge_checks_every_end_condition_and_path_quickly(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                s.say("go")
                dt, r = timed(lambda: s.bash_ok("git merge feature/x"))
                self.assertLess(dt, HOOK_BUDGET_S)

    def test_recording_and_listing_stay_quick(self):
        for n, p in self.each():
            with self.subTest(lessons=n):
                s = Session(p)
                s.start()
                s.say("from now on the zebra module keeps quokka order")
                dt, r = timed(lambda: s.add(lesson(rule=f"Zebra module keeps quokka order {n}.", why="Because zebras.",
                                                   scope={"paths": ["src/zebra/**"]})))
                self.assertEqual(r.code, 0, r)
                self.assertLess(dt, HOOK_BUDGET_S)
                dt, r = timed(lambda: p.nsit("list"))
                self.assertEqual(r.code, 0, r)
                self.assertLess(dt, HOOK_BUDGET_S)
                self.assertEqual(len(r.out.splitlines()), n + 1)  # every lesson, one line each


HUGE = 20_000  # characters of rule, of why, and of the person's words


class AVeryLargeLesson(unittest.TestCase):
    """One lesson whose rule, why and quoted words are each 20,000 characters (a paste gone wrong). `nsit add`
    keeps the person's words clipped and refuses a rule or why that long (see test_add_refusals.py), so the
    long rule and why come from a hand edit of the file: a lesson on disk from before the limits, or edited by a
    person. Wherever it is shown it costs one short line, like any other lesson."""

    @classmethod
    def setUpClass(cls):
        cls.holder = _Holder()
        cls.p = p = Project.make(cls.holder)
        words = "from now on don't run psql by hand, " + "keep invoices in integer cents " * (HUGE // 31)
        s = Session(p)
        s.start()
        s.say(words)
        cls.added = s.add(lesson(source={"by": "user", "words": words.strip()},
                                 scope={"paths": ["src/billing/**"], "commands": [r"\bpsql\b"]}))
        (file,) = p.lesson_files()
        cls.size_after_add = file.stat().st_size  # what `nsit add` wrote, before the hand edit below
        cls.log_size_after_add = (p.store / "log.jsonl").stat().st_size
        text = file.read_text()
        for key, long in (("rule", "Keep money in integer cents " + "really " * (HUGE // 7) + "."),
                          ("why", "Because " + "rounding " * (HUGE // 9) + ".")):
            text = re.sub(rf"^{key}: .*$", lambda _: f"{key}: {json.dumps(long)}", text, count=1, flags=re.M)
        file.write_text(text)
        (p.root / "src" / "billing").mkdir(parents=True)
        (p.root / "src" / "billing" / "a.js").write_text("a\n")

    @classmethod
    def tearDownClass(cls):
        cls.holder.doCleanups()

    def session(self):
        s = Session(self.p)
        s.start()
        s.say("go")
        return s

    def test_it_is_kept(self):
        self.assertEqual(self.added.code, 0, self.added)
        self.assertEqual(len(self.p.lesson_files()), 1)

    def test_at_session_start_and_in_an_injection_it_is_one_short_line(self):
        s = Session(self.p)
        self.assertLessEqual(len(s.start().context()), DIGEST_CHARS)
        s.say("go")
        ctx = s.read("src/billing/a.js").context()
        (line,) = lesson_lines(ctx)
        self.assertLessEqual(len(line), LINE_MAX)

    def test_in_a_gate_refusal_it_is_one_short_line(self):
        s = self.session()
        r = s.pre_edit("src/billing/new.js", tool="Write", content="x")  # a new file in its folder
        (line,) = lesson_lines(r.json()["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertLessEqual(len(line), LINE_MAX)

    def test_next_to_a_failing_command_it_is_one_short_line(self):
        s = self.session()
        (line,) = lesson_lines(s.bash_failed("psql -c 'select 1'", "Exit code 2\nconnection refused").context())
        self.assertLessEqual(len(line), LINE_MAX)

    def test_when_an_action_breaks_it_the_note_stays_short(self):
        s = self.session()
        ctx = s.bash_ok("psql -c 'select 1'").context()
        self.assertIsNotNone(ctx)
        self.assertLessEqual(len(ctx), INJECTION_CHARS)

    def test_when_the_person_says_it_again_the_note_stays_short(self):
        s = Session(self.p)
        s.start()
        ctx = s.say("I told you, keep invoices in integer cents").context()
        self.assertIn("saying again", ctx)
        self.assertLessEqual(len(ctx), 1500)  # header, one line, and the nudge that rides along

    def test_the_lesson_file_stays_small(self):
        self.assertLess(self.size_after_add, 10_000)

    def test_the_log_stays_small(self):
        self.assertLess(self.log_size_after_add, 10_000)

    def test_nsit_list_shows_it_on_one_short_line(self):
        (line,) = self.p.nsit("list").out.splitlines()
        self.assertLessEqual(len(line), LINE_MAX)


class ALessonWithALongScope(unittest.TestCase):
    """`nsit list` is one short line per lesson even when the lesson names twenty long paths."""

    def test_nsit_list_shows_it_on_one_short_line_and_keeps_the_lesson_whole(self):
        holder = _Holder()
        p = Project.make(holder)
        s = Session(p)
        s.start()
        s.say("rules")
        paths = [f"src/{'deeply/nested/' * 8}module{i}/**" for i in range(20)]
        r = s.add(lesson(rule="Keep money in integer cents " + "really " * 30 + "everywhere.", scope={"paths": paths}))
        self.assertEqual(r.code, 0, r)
        (line,) = p.nsit("list").out.splitlines()
        self.assertLessEqual(len(line), LINE_MAX)
        self.assertIn("L-0001", line)
        self.assertIn("src/", line)
        self.assertIn("really really", (p.lesson_files()[0]).read_text())  # the file keeps what the list clips
        holder.doCleanups()


class ManyLessonsBrokenAtOnce(unittest.TestCase):
    """Sixty reminders in the same command scope, all broken by one command."""

    @classmethod
    def setUpClass(cls):
        cls.holder = _Holder()
        cls.p = p = Project.make(cls.holder)
        s = Session(p)
        s.start()
        s.say("rules")
        for i in range(60):
            r = s.add(lesson(rule=f"Use the wrapper, not a raw push, case {i} ab{i} cd{i}.", why=f"Reason {i} xy{i}.",
                             scope={"commands": [r"\bgit push\b"]}), "--distinct")
            assert r.code == 0, r

    @classmethod
    def tearDownClass(cls):
        cls.holder.doCleanups()

    def test_next_to_the_error_at_most_five_are_shown(self):
        s = Session(self.p)
        s.start()
        s.say("push")
        self.assertLessEqual(len(lesson_lines(s.bash_failed("git push origin main", "Exit code 1\nrejected").context())),
                             INJECT_MAX)

    def test_the_violation_notes_are_capped_like_any_injection(self):
        s = Session(self.p)
        s.start()
        s.say("push")
        ctx = s.bash_ok("git push origin main").context()
        self.assertIsNotNone(ctx)
        self.assertLessEqual(len(ctx), INJECTION_CHARS + 400)
        self.assertEqual(len(lesson_lines(ctx)), INJECT_MAX)
        self.assertIn("and 55 more", ctx)


class AHugePrompt(unittest.TestCase):
    """A 1 MB message (a pasted log) with a lesson in it: kept, and nothing grows with it but the session scratch."""

    def test_it_is_handled_quickly_and_what_is_kept_is_clipped(self):
        holder = _Holder()
        p = Project.make(holder)
        self.addCleanup(holder.doCleanups)
        s = Session(p)
        s.start()
        text = "from now on use pnpm. " + "lorem ipsum dolor sit amet " * 40_000
        for label, call in (("prompt", lambda: s.say(text)), ("send-back", lambda: s.stop()),
                            ("draft", lambda: s.stop(active=True))):
            with self.subTest(moment=label):
                dt, r = timed(call)
                self.assertEqual(r.code, 0, r)
                self.assertLess(dt, HOOK_BUDGET_S)
        (draft,) = p.draft_files()
        self.assertLess(draft.stat().st_size, 2_000)
        r = p.nsit("add", stdin=json.dumps(lesson(rule="Use pnpm.", source={"by": "user", "words": "use pnpm"})))
        self.assertEqual(r.code, 0, r)
        self.assertLess(p.lesson_files()[0].stat().st_size, 3_000)


class TheModelChecksPrompt(unittest.TestCase):
    """What goes to the background model check per message: at most the 4,000-character message and 20 skipped
    remarks of 300 characters, inside a fixed instruction (README, "The model call")."""

    def test_it_stays_under_12500_characters_whatever_the_message_and_the_remarks(self):
        holder = _Holder()
        p = Project.make(holder)
        self.addCleanup(holder.doCleanups)
        seen = Path(tempfile.mkdtemp(prefix="nsit-judge-in-"))
        self.addCleanup(shutil.rmtree, seen, True)
        p.env_extra["NSIT_JUDGE"] = f"cat > '{seen}'/\"$$\".txt; echo NONE"
        s = Session(p)
        s.start()
        for i in range(25):  # more than are kept
            s.say(f"please never {i} " + "do the thing with the widgets in the corner " * 10)
            self.assertEqual(p.nsit("skip", "--reason", "one-off").code, 0)
        s.say("from now on " + "x y " * 5_000)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and len(list(seen.glob("*.txt"))) < 26:
            time.sleep(0.05)
        time.sleep(0.3)
        sizes = [len(f.read_text()) for f in seen.glob("*.txt")]
        self.assertTrue(sizes)
        self.assertLess(max(sizes), 12_500)


if __name__ == "__main__":
    unittest.main()
