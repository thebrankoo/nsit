"""Several Claude Code sessions in one project, changing the lessons at the same moment.

Each test is a race the research in docs/research/race-condition-tests.md found (R1 to R7 there). A race is
forced, never left to timing: the run under test goes in a subprocess of its own with one plugin function wrapped
(the way test_end_conditions.OneGitSnapshot wraps ending._git), and the first time that function is called it
starts the competing run. The wrapper waits up to WAIT seconds for the competing run. A run that is still going
after that is waiting on a lock the first one holds, which is the fixed behaviour, so it is let finish afterwards.
That way the same test fails today and passes once the write is locked, without hanging either way.

The tests that fail today are marked expectedFailure (tests/ACCEPTANCE.md, "Known gaps"). If a fix renames the
wrapped function, the wrapper stops firing and the test fails on that, so move the hook point with the fix.
"""
import json
import os
import random
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from harness import CLI, HOOK, PLUGIN, PluginTest, Result, Session, lesson, split_listing

WAIT = 3  # seconds the wrapper waits for the competing run before letting its own write go first

FREEZE = lesson(rule="Do not change files in src/pages/pricing/.", why="The redesign is rewriting that page.",
                source={"by": "user", "words": "leave src/pages/pricing alone until the redesign lands"},
                scope={"paths": ["src/pages/pricing/**"]})
PRICING = "src/pages/pricing/Plans.tsx"
REMARK_A = "from now on we use pnpm, npm rewrites the lockfile"
REMARK_B = "from now on never push to main directly, open a pull request"

# Runs one hook (payload on stdin) or one `nsit` command with the plugin function `at` wrapped. The first call for
# which `when` holds starts the competing run (`argv`, `stdin`, `env`), waits up to WAIT seconds for it, then goes
# on. Writes FORCED=[exit codes of the competing runs] to stderr at the end, so the test can tell it fired.
FORCED = r'''
import importlib, json, subprocess, sys
cfg = json.loads(sys.argv[1])
sys.path.insert(0, cfg["lib"])
from nsit import cli, hooks
module, *owner, name = cfg["at"].split(".")
target = importlib.import_module("nsit." + module)
for part in owner:
    target = getattr(target, part)
real = getattr(target, name)
when = eval("lambda *a, **k: " + cfg["when"])
started = []
def wrapped(*a, **k):
    if not started and when(*a, **k):
        p = subprocess.Popen(cfg["argv"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, cwd=cfg["cwd"], env=cfg["env"])
        started.append(p)
        p.stdin.write(cfg["stdin"])
        p.stdin.close()
        p.stdin = None
        try:
            p.wait(timeout=cfg["wait"])
        except subprocess.TimeoutExpired:
            pass  # it waits on a lock this run holds: it goes after
    return real(*a, **k)
setattr(target, name, wrapped)
code = 0
if cfg["entry"] == "hook":
    hooks.main(sys.stdin, sys.stdout)
else:
    code = cli.main(cfg["args"], sys.stdin, sys.stdout, sys.stderr)
for p in started:
    p.communicate(timeout=30)
sys.stderr.write("\nFORCED=" + json.dumps([p.returncode for p in started]))
sys.exit(code)
'''

# Runs one `nsit` command and kills it (SIGKILL, as a hook timeout may) just before a lesson file is moved into
# place: its temp file is written, the lesson file is not.
KILLED_BEFORE_REPLACE = r'''
import os, signal, sys
sys.path.insert(0, sys.argv[1])
from nsit import cli
real = os.replace
def replace(src, dst, *a, **k):
    if os.path.basename(os.path.dirname(str(dst))) == "lessons" and str(dst).endswith(".md"):
        os.kill(os.getpid(), signal.SIGKILL)
    return real(src, dst, *a, **k)
os.replace = replace
sys.exit(cli.main(sys.argv[2:], sys.stdin, sys.stdout, sys.stderr))
'''


class RaceTest(PluginTest):
    def hook_env(self):
        return self.project.env(CLAUDE_PROJECT_DIR=str(self.project.root), CLAUDE_PLUGIN_ROOT=str(PLUGIN))

    def captured(self, call):
        """(payload, env) of the hook a Session call would run, without running it."""
        got = []
        real = self.project.hook
        self.project.hook = lambda payload, env=None, raw=None: got.append((payload, env))
        try:
            call()
        finally:
            self.project.hook = real
        (payload, env), = got
        return payload, env or self.hook_env()

    def hook_run(self, call):
        """The competing run: the hook a Session call would run, as (argv, stdin, env)."""
        payload, env = self.captured(call)
        return ["/bin/sh", str(HOOK)], json.dumps(payload), env

    def person_runs(self, *args):
        """The competing run: `nsit <args>` in the person's own terminal, as (argv, stdin, env)."""
        return [str(CLI), *args], "", self.project.env()

    def forced_hook(self, call, at, when, other):
        """Run the hook of a Session call with `at` wrapped (see FORCED); `other` starts at the first call for
        which `when` holds. Returns the hook's Result."""
        payload, env = self.captured(call)
        argv, stdin, other_env = other
        cfg = {"lib": str(PLUGIN / "lib"), "at": at, "when": when, "argv": argv, "stdin": stdin, "env": other_env,
               "cwd": str(self.project.root), "wait": WAIT, "entry": "hook"}
        proc = subprocess.run([sys.executable, "-I", "-c", FORCED, json.dumps(cfg)], input=json.dumps(payload),
                              capture_output=True, text=True, cwd=self.project.root, env=env, timeout=90)
        self.assertIn("FORCED=", proc.stderr, proc)
        codes = json.loads(proc.stderr.rsplit("FORCED=", 1)[1])
        self.assertEqual(len(codes), 1, f"{at} was never called with {when}: the race was not forced")
        return Result(proc)

    def forced_nsit(self, args, data, at, other):
        """Run `nsit <args>` (the lesson `data` on stdin) with `at` wrapped (see FORCED); `other` starts at its
        first call. Returns the Result of the wrapped run."""
        argv, stdin, other_env = other
        cfg = {"lib": str(PLUGIN / "lib"), "at": at, "when": "True", "argv": argv, "stdin": stdin,
               "env": other_env, "cwd": str(self.project.root), "wait": WAIT, "entry": "cli", "args": args}
        proc = subprocess.run([sys.executable, "-I", "-c", FORCED, json.dumps(cfg)], input=json.dumps(data),
                              capture_output=True, text=True, cwd=self.project.root, env=self.project.env(),
                              timeout=90)
        self.assertIn("FORCED=", proc.stderr, proc)
        codes = json.loads(proc.stderr.rsplit("FORCED=", 1)[1])
        self.assertEqual(codes, [0], f"{at} was never called, or the other run failed: {proc.stderr}")
        return Result(proc)

    def logged(self, action, lesson_id=None):
        return [e for e in self.project.log() if e["action"] == action and lesson_id in (None, e.get("id"))]

    def archived(self):
        d = self.project.store / "lessons" / "archive"
        return sorted(d.glob("*.md")) if d.is_dir() else []


class EndedStaysEnded(RaceTest):
    """R1. Session B counts a violation of L-0001 while the person ends it from a terminal. B read the lesson
    before the end and writes it back after: the lesson comes back active, and the next session start renumbers
    its archived copy to L-0002. A gate or block lesson the person ended is quietly in force again."""

    def test_a_lesson_ended_while_another_session_counts_a_violation_stays_ended(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("leave src/pages/pricing alone until the redesign lands")
        self.assertEqual(a.add(FREEZE).code, 0)
        self.project.set_mode("L-0001", "remind")  # a leave-alone rule on a path starts in block
        b.start()
        b.say("tidy the plans table")
        self.forced_hook(lambda: b.post_edit(PRICING), "store.Store.write_lesson",
                         "len(a) > 2 and a[2] is not None and a[2].parent == a[0].lessons_dir"
                         " and a[1].get('violations')",
                         self.person_runs("end", "L-0001", "--because", "the redesign shipped"))
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        self.assertIn('status: "ended"', archived.read_text())
        Session(self.project).start()
        self.assertEqual(self.logged("renumber"), [])
        active, ended = split_listing(self.project.nsit("list").out)
        self.assertNotIn("L-0001", active)
        self.assertIn("L-0001", ended)


class SupersedeWhileAnotherSessionUpdates(RaceTest):
    """R1, the last variant. A supersedes L-0001 while B updates it. A read L-0001 before B's update and archives
    it after: B's change must not be lost with the old copy."""

    def test_superseding_a_lesson_while_another_session_updates_it_loses_neither_change(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("we use pnpm here, npm rewrites the lockfile")
        old = lesson(rule="Use pnpm to install packages.", why="npm rewrites the lockfile.",
                     scope={"tasks": ["install", "dependencies"]},
                     source={"by": "user", "words": "we use pnpm here"})
        self.assertEqual(a.add(old).code, 0)
        b.start()
        b.say("we use pnpm here, and the CI image has it")
        update = dict(old, why="npm rewrites the lockfile, and the CI image only has pnpm.")
        new = lesson(rule="Use npm to install packages.", why="We moved off pnpm.",
                     scope={"tasks": ["install", "dependencies"]},
                     source={"by": "user", "words": "we use npm here"})
        r = self.forced_nsit(["add", "--supersedes", "L-0001"], new, "store.Store.supersede_lesson",
                             ([str(CLI), "add", "--update", "L-0001"], json.dumps(update), self.project.env()))
        self.assertEqual(r.code, 0, r)
        (active,) = self.project.lesson_files()
        self.assertIn("Use npm to install packages.", active.read_text())
        (archived,) = self.archived()
        text = archived.read_text()
        self.assertIn('status: "superseded"', text)
        self.assertIn("the CI image only has pnpm", text)
        self.assertEqual(len(self.logged("update", "L-0001")), 1)
        self.assertEqual(len(self.logged("supersede", "L-0001")), 1)


class DraftsFromTwoSessions(RaceTest):
    """R2. Two terminals, each with a remark that looks like a lesson and was not recorded. Both people send their
    next message at once, and each session saves its remark as a draft: both pick D-0001, one overwrites the
    other."""

    def test_two_sessions_saving_a_draft_at_once_both_keep_their_remark(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        b.start()
        a.say(REMARK_A)
        b.say(REMARK_B)
        self.forced_hook(lambda: a.say("now add a test script"), "drafts._write", "True",
                         self.hook_run(lambda: b.say("and a lint script")))
        drafts = [f.read_text() for f in self.project.draft_files()]
        self.assertEqual(len(drafts), 2, drafts)
        self.assertTrue(any(REMARK_A in d for d in drafts), drafts)
        self.assertTrue(any(REMARK_B in d for d in drafts), drafts)
        ids = [e["id"] for e in self.logged("draft")]
        self.assertEqual(len(set(ids)), 2, ids)


class DraftAnotherSessionRemoved(RaceTest):
    """A draft is found, and another session removes it before this run does. The run says so: no traceback."""

    UNLINK_OF_A_DRAFT = "a[0].name.startswith('D-')"

    def make_draft(self):
        a = Session(self.project)
        a.start()
        a.say(REMARK_A)
        a.stop()
        a.stop(active=True)
        self.assertEqual([f.name for f in self.project.draft_files()], ["D-0001.md"])

    def forced_unlink(self, args, data):
        """`nsit <args>` with the draft's unlink wrapped: the person's own `nsit discard D-0001` runs first."""
        argv, stdin, other_env = self.person_runs("discard", "D-0001")
        cfg = {"lib": str(PLUGIN / "lib"), "at": "store.Path.unlink", "when": self.UNLINK_OF_A_DRAFT, "argv": argv,
               "stdin": stdin, "env": other_env, "cwd": str(self.project.root), "wait": WAIT, "entry": "cli",
               "args": args}
        proc = subprocess.run([sys.executable, "-I", "-c", FORCED, json.dumps(cfg)], input=json.dumps(data),
                              capture_output=True, text=True, cwd=self.project.root, env=self.project.env(),
                              timeout=90)
        self.assertIn("FORCED=", proc.stderr, proc)
        codes = json.loads(proc.stderr.rsplit("FORCED=", 1)[1])
        self.assertEqual(codes, [0], f"the draft was never unlinked, or the other run failed: {proc.stderr}")
        return Result(proc)

    def test_discarding_a_draft_another_session_just_removed_says_so(self):
        self.make_draft()
        r = self.forced_unlink(["discard", "D-0001"], "")
        self.assertEqual(r.code, 2, r)
        self.assertNotIn("Traceback", r.err)
        self.assertIn("no draft 'D-0001'", r.err)
        self.assertEqual(self.project.draft_files(), [])
        self.assertEqual(len(self.logged("discard-draft")), 1)  # the other session's, not a second one

    def test_completing_a_draft_another_session_just_removed_keeps_the_lesson_and_says_so(self):
        self.make_draft()
        r = self.forced_unlink(["add"], {**lesson(rule="Use pnpm, never npm."), "from_draft": "D-0001"})
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("Traceback", r.err)
        self.assertIn("D-0001 was already gone", r.out)
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.assertEqual(self.logged("complete-draft"), [])  # nothing was completed by this run


class SessionsStartingTogether(RaceTest):
    """R3. Starts come together: tmux or the IDE restoring windows, scripts fanning out `claude -p`. Each start
    ends the lessons whose condition is met and sweeps the folders of sessions idle for a day."""

    def test_two_starts_end_a_lesson_whose_day_has_come_once(self):
        self.project.env_extra["NSIT_NOW"] = "2026-12-01T10:00:00Z"
        s = Session(self.project)
        s.start()
        s.say("keep the old checkout until the 5th, then it goes")
        r = s.add(lesson(rule="Keep the old checkout flow.", scope={"paths": ["src/checkout/**"]},
                         until={"kind": "date", "date": "2026-12-05"}))
        self.assertEqual(r.code, 0, r)
        self.project.env_extra["NSIT_NOW"] = "2026-12-05T10:00:00Z"
        a, b = Session(self.project), Session(self.project)
        self.forced_hook(a.start, "store.Store.write_lesson",
                         "len(a) > 2 and a[2] is not None and a[2].parent == a[0].archive_dir",
                         self.hook_run(b.start))
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(len(self.archived()), 1)
        self.assertEqual(len(self.logged("end", "L-0001")), 1, self.project.log())

    def idle_session(self):
        """A session that said something flagged, then crashed (no SessionEnd) a day and an hour ago."""
        c = Session(self.project)
        c.start()
        c.say(REMARK_A)
        folder = self.project.store / ".state" / c.id
        day_ago = time.time() - 25 * 3600
        for f in [folder, *folder.iterdir()]:
            os.utime(f, (day_ago, day_ago))
        return c, folder

    def test_two_starts_sweep_an_idle_session_once(self):
        c, folder = self.idle_session()
        a, b = Session(self.project), Session(self.project)
        self.forced_hook(a.start, "drafts._next_id", "True", self.hook_run(b.start))
        self.assertFalse(folder.exists())
        drafts = self.project.draft_files()
        self.assertEqual(len(drafts), 1, [d.read_text() for d in drafts])
        self.assertIn(REMARK_A, drafts[0].read_text())

    def test_a_sweep_that_crashed_after_its_claim_is_finished_at_a_later_start_once(self):
        c, folder = self.idle_session()
        state = folder.parent
        claim = state / f"{c.id}.sweeping-{int(time.time()) - 600}-4242"  # a start claimed it, then was killed
        folder.rename(claim)
        a, b = Session(self.project), Session(self.project)
        self.forced_hook(a.start, "drafts._next_id", "True", self.hook_run(b.start))
        self.assertEqual([d.name for d in state.iterdir() if d.name.startswith(c.id)], [])
        drafts = self.project.draft_files()
        self.assertEqual(len(drafts), 1, [d.read_text() for d in drafts])
        self.assertIn(REMARK_A, drafts[0].read_text())

    def test_a_claim_another_start_made_a_moment_ago_is_left_to_it(self):
        c, folder = self.idle_session()
        claim = folder.parent / f"{c.id}.sweeping-{int(time.time())}-4242"  # that start is still working on it
        folder.rename(claim)
        Session(self.project).start()
        self.assertTrue(claim.is_dir())
        self.assertEqual(self.project.draft_files(), [])


INJECT_MAX = 5  # render.INJECT_MAX: the most lessons one message adds


class ChangesFromAnotherSession(RaceTest):
    """R4 and R5: not timing races but stale views. Each session keeps its own record of what it was shown, so a
    lesson changed or recorded in another session does not reach this one."""

    def test_a_lesson_updated_in_another_session_is_shown_again_here(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("billing code keeps money in cents")
        self.assertEqual(a.add(lesson(rule="Billing code keeps money in cents.",
                                      scope={"paths": ["src/billing/**"]})).code, 0)
        a.read("src/billing/fees.js")
        b.start()
        b.say("no, integer cents, and never parseFloat on an amount")
        r = b.add(lesson(rule="Billing code keeps money as integer cents, never parseFloat.",
                         scope={"paths": ["src/billing/**"]}), "--update", "L-0001")
        self.assertEqual(r.code, 0, r)
        self.assertIn("never parseFloat", a.read("src/billing/tax.js").context() or "")

    def test_a_gate_lesson_that_moved_up_a_mode_in_another_session_stops_the_next_edit_here_once(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("billing code keeps money in cents")
        self.assertEqual(a.add(lesson(rule="Billing code keeps money in cents.",
                                      scope={"paths": ["src/billing/**"]})).code, 0)
        self.project.set_mode("L-0001", "gate")
        (self.project.root / "src/billing").mkdir(parents=True)
        (self.project.root / "src/billing/fees.js").write_text("old\n")
        self.assertIn('"deny"', a.pre_edit("src/billing/fees.js").out)  # the gate stops the first edit
        self.assertEqual(a.pre_edit("src/billing/fees.js").out, "")      # the retry passes
        b.start()
        path = next(f for f in self.project.lesson_files() if f.name.startswith("L-0001"))
        path.write_text(path.read_text().replace('mode: "gate"', 'mode: "block"', 1))  # B's escalation
        self.assertIn('"deny"', a.pre_edit("src/billing/fees.js").out)
        self.assertEqual(a.pre_edit("src/billing/fees.js").out, "")

    def test_a_lesson_that_did_not_change_is_shown_once_here(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("billing code keeps money in cents")
        self.assertEqual(a.add(lesson(rule="Billing code keeps money in cents.",
                                      scope={"paths": ["src/billing/**"]})).code, 0)
        self.assertIn("cents", a.read("src/billing/fees.js").context() or "")
        b.start()  # another session starts and reads: nothing about the lesson changed
        b.read("src/billing/fees.js")
        self.assertFalse(a.read("src/billing/tax.js").context())

    def test_an_always_on_lesson_recorded_in_another_session_reaches_this_one(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("what does fees.js do?")
        b.start()
        b.say("from now on always answer in British English")
        r = b.add(lesson(rule="Answer in British English.", why="The client is in London.",
                         source={"by": "user", "words": "always answer in British English"}))
        self.assertEqual(r.code, 0, r)
        seen = (a.say("and tax.js?").context() or "") + (a.read("README.md").context() or "")
        self.assertEqual(seen.count("British English"), 1, seen)

    def test_an_always_on_lesson_shown_at_session_start_is_not_shown_again_on_each_message(self):
        b = Session(self.project)
        b.start()
        b.say("from now on always answer in British English")
        self.assertEqual(b.add(lesson(rule="Answer in British English.", why="The client is in London.",
                                      source={"by": "user", "words": "always answer in British English"})).code, 0)
        a = Session(self.project)
        self.assertIn("British English", a.start().context() or "")  # told at session start
        self.assertFalse(a.say("what does fees.js do?").context())
        self.assertFalse(a.say("and tax.js?").context())

    def test_an_always_on_lesson_updated_in_another_session_is_shown_again_once(self):
        a, b = Session(self.project), Session(self.project)
        b.start()
        b.say("always answer in British English")
        self.assertEqual(b.add(lesson(rule="Answer in British English.", why="The client is in London.",
                                      source={"by": "user", "words": "always answer in British English"})).code, 0)
        a.start()
        self.assertFalse(a.say("what does fees.js do?").context())
        r = b.add(lesson(rule="Answer in British English, with metric units.", why="The client is in London.",
                         source={"by": "user", "words": "and metric units"}), "--update", "L-0001")
        self.assertEqual(r.code, 0, r)
        self.assertIn("metric units", a.say("and tax.js?").context() or "")
        self.assertFalse(a.say("and the readme?").context())

    def test_a_message_adds_at_most_the_cap_of_lessons_and_the_rest_come_with_the_next(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        b.start()
        b.say("a few standing rules")
        count = INJECT_MAX + 2
        for i in range(count):
            r = b.add(lesson(rule=f"Standing rule number {i} about topic{i}.", why="Said so.",
                             source={"by": "user", "words": f"rule {i}"}), "--distinct")
            self.assertEqual(r.code, 0, r)
        first = a.say("what does fees.js do?").context() or ""
        self.assertEqual(first.count("Standing rule number"), INJECT_MAX, first)
        second = a.say("and tax.js?").context() or ""
        self.assertEqual(second.count("Standing rule number"), count - INJECT_MAX, second)
        self.assertFalse(a.say("and the readme?").context())


class KilledMidWrite(RaceTest):
    """R6. Claude Code cancels a hook at its timeout, the person hits Ctrl-C on `nsit add`, or quits during a
    session start. A kill must never leave a torn file, nor junk in the committed folder."""

    def test_a_kill_before_the_lesson_is_moved_into_place_leaves_no_temp_file(self):
        s = Session(self.project)
        s.start()
        s.say("billing code keeps money as integer cents")
        proc = subprocess.run([sys.executable, "-I", "-c", KILLED_BEFORE_REPLACE, str(PLUGIN / "lib"), "add"],
                              input=json.dumps(lesson()), capture_output=True, text=True, cwd=self.project.root,
                              env=self.project.env(), timeout=30)
        self.assertEqual(proc.returncode, -9, proc)
        Session(self.project).start()
        left = [p for p in self.project.store.rglob("*.tmp") if ".state" not in p.parts]
        self.assertEqual(left, [])

    def test_two_writes_of_one_file_at_once_never_share_a_temp_file(self):
        import threading
        sys.path.insert(0, str(PLUGIN / "lib"))
        from nsit import store as store_module
        target = self.project.root / "target.txt"
        seen, both_written = [], threading.Barrier(2, timeout=10)
        real = os.replace

        def replace(src, dst, *a, **k):
            seen.append(str(src))
            both_written.wait()  # both temp files exist before either is moved into place
            return real(src, dst, *a, **k)

        def write(text):
            store_module._write_atomic(target, text)

        os.replace = replace
        try:
            threads = [threading.Thread(target=write, args=(t,)) for t in ("one", "two")]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=15)
        finally:
            os.replace = real
        self.assertEqual(len(set(seen)), 2, seen)
        self.assertIn(target.read_text(), ("one", "two"))
        self.assertEqual(list(self.project.root.glob("*.tmp")), [])

    def test_kills_at_random_moments_leave_every_lesson_and_log_line_readable(self):
        s = Session(self.project)
        s.start()
        s.say("leave src/pages/pricing alone until the redesign lands")
        self.assertEqual(s.add(FREEZE).code, 0)
        rng = random.Random(40)
        for i in range(30):
            if i % 2:
                argv, stdin, env = [str(CLI), "add", "--distinct"], json.dumps(
                    lesson(rule=f"Rule {i} for dir{i}.", why=f"w{i}", scope={"paths": [f"dir{i}/**"]})), \
                    self.project.env()
            else:
                argv, stdin, env = self.hook_run(lambda: s.post_edit(PRICING))
            p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, text=True, cwd=self.project.root, env=env)
            p.stdin.write(stdin)
            p.stdin.close()
            time.sleep(rng.uniform(0.02, 0.15))
            p.kill()
            p.wait(timeout=10)
        self.project.log()  # every line parses
        for f in self.project.lesson_files():
            self.assertTrue(self.project.field(f.name[:6], "id").startswith("L-"), f)
        out = Session(self.project).start().json()
        self.assertNotIn("Not applied", out.get("systemMessage", ""))
        self.assertEqual(self.project.nsit("list").code, 0)


class LockedWritesFromTwoSessions(RaceTest):
    """R7, a guard: what the lessons lock and the failures lock already hold must still hold with two sessions
    in one burst, so the fixes for R1 to R3 don't break it."""

    def test_adds_violations_and_failures_from_two_sessions_at_once_are_all_kept(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        b.start()
        a.say("leave src/pages/pricing alone until the redesign lands")
        self.assertEqual(a.add(FREEZE).code, 0)
        self.project.set_mode("L-0001", "remind")  # a leave-alone rule on a path starts in block
        b.say("work on the project")
        rules = {f"Rule {who}{n} for its own folder.": (s, f"dir{who}{n}") for who, s in (("A", a), ("B", b))
                 for n in (1, 2)}
        calls = [lambda rule=rule, s=s, d=d: s.add(lesson(rule=rule, why="w", scope={"paths": [f"{d}/**"]}),
                                                    "--distinct")
                 for rule, (s, d) in rules.items()]
        calls += [lambda: a.post_edit(PRICING), lambda: b.post_edit(PRICING),
                  lambda: a.bash_failed("pnpm run build", error="Exit code 1\nError: cannot find module 'a'"),
                  lambda: b.bash_failed("pnpm test", error="Exit code 1\nError: cannot find module 'b'")]
        with ThreadPoolExecutor(len(calls)) as pool:
            results = list(pool.map(lambda call: call(), calls))
        for r in results:
            self.assertEqual(r.code, 0, r)

        ids = [self.project.field(f.name[:6], "id") for f in self.project.lesson_files()]
        self.assertEqual(len(ids), 5, ids)
        self.assertEqual(len(set(ids)), 5, ids)
        for rule, (s, _) in rules.items():
            (text,) = [f.read_text() for f in self.project.lesson_files() if rule in f.read_text()]
            self.assertIn(s.id, text)
        self.assertEqual(self.project.field("L-0001", "violations"), 2)
        self.assertEqual(self.project.field("L-0001", "mode"), "block")
        self.assertEqual(len(self.logged("escalate", "L-0001")), 1)
        failures = json.loads((self.project.store / "failures.json").read_text())
        self.assertEqual(len({f["id"] for f in failures}), 2, failures)
        self.assertEqual({f["session"] for f in failures}, {a.id, b.id})


if __name__ == "__main__":
    unittest.main()
