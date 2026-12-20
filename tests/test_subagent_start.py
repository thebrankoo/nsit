"""Issue #15: a subagent starts with an empty context, so it gets the always-on lessons when it starts."""
import json
import subprocess
import unittest

from harness import PLUGIN, PluginTest, Session, lesson

DIGEST_LINES, DIGEST_CHARS = 8, 1500  # the limits of the session-start digest (spec: 8 lines, 1,500 characters)
BODY = "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"  # long enough for every token shape
CENTS = lesson()
PNPM = lesson(rule="Use pnpm, not npm.", why="npm rewrites the lockfile.")
BILLING = lesson(rule="Billing code keeps money as integer cents.", scope={"paths": ["src/billing/**"]})
CHECKOUT = lesson(rule="Checkout totals are computed on the server.", scope={"tasks": ["checkout", "cart"]})


class SubagentStartTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def record(self, *lessons):
        for data in lessons:
            r = self.s.add(data, "--distinct")
            self.assertEqual(r.code, 0, r)

    def subagent(self):
        return Session(self.project, self.s.id).subagent_start()

    def lines(self, ctx):
        return [line for line in ctx.splitlines() if line.startswith("- ")]


class TheLessonsAreGiven(SubagentStartTest):
    def test_two_always_on_lessons_one_line_each_under_a_follow_them_header(self):
        self.record(CENTS, PNPM)
        r = self.subagent()
        self.assertEqual(r.code, 0, r)
        out = r.json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SubagentStart")
        ctx = out["additionalContext"]
        self.assertEqual(self.lines(ctx), [
            "- [L-0001] Keep money amounts as integer cents. Why: Float rounding put wrong totals on invoices.",
            "- [L-0002] Use pnpm, not npm. Why: npm rewrites the lockfile."])
        head = ctx.splitlines()[0]
        self.assertTrue(head.startswith("[nsit]"), head)
        self.assertIn("follow them", head)
        self.assertEqual(len(ctx.splitlines()), 3, ctx)

    def test_nothing_but_the_lessons(self):
        self.record(CENTS)
        self.s.say("keep it in a draft please, always use cents everywhere")  # may leave a draft behind
        r = self.subagent()
        ctx = r.context()
        self.assertNotIn("nsit add", ctx)
        self.assertNotIn("nsit end", ctx)
        self.assertNotIn("record-lesson", ctx)
        self.assertNotIn("draft", ctx.lower())
        self.assertNotIn("stale", ctx.lower())
        self.assertNotIn("ended", ctx.lower())
        self.assertNotIn("systemMessage", r.json())
        self.assertEqual(set(r.json()), {"hookSpecificOutput"})

    def test_every_kind_of_subagent_gets_them(self):
        self.record(CENTS)
        for kind in ("Explore", "Plan", "general-purpose", "my-custom-agent", ""):
            with self.subTest(agent_type=kind):
                r = Session(self.project, self.s.id).subagent_start(agent_type=kind)
                self.assertIn("integer cents", r.context())

    def test_it_works_before_any_session_start_ran_here(self):
        self.record(CENTS)
        r = Session(self.project).subagent_start()  # another session id, no SessionStart seen
        self.assertIn("integer cents", r.context())

    def test_a_commands_only_lesson_is_not_given_to_a_subagent_at_start(self):
        self.record(lesson(rule="Use pnpm, not npm.", scope={"commands": ["^npm "]}))
        self.assertIsNone(self.subagent().context())  # it comes up at its command, not in the digest


class WhatStaysOut(SubagentStartTest):
    def test_scoped_lessons_stay_out(self):
        self.record(BILLING, CHECKOUT, CENTS)
        ctx = self.subagent().context()
        self.assertIn("integer cents", ctx)
        self.assertNotIn("Billing code", ctx)
        self.assertNotIn("Checkout totals", ctx)
        self.assertEqual(len(self.lines(ctx)), 1)

    def test_only_scoped_lessons_means_nothing_is_printed(self):
        self.record(BILLING, CHECKOUT)
        r = self.subagent()
        self.assertEqual((r.code, r.out), (0, ""))

    def test_an_ended_lesson_stays_out(self):
        self.record(CENTS, PNPM)
        self.end_lesson("L-0001")
        ctx = self.subagent().context()
        self.assertNotIn("integer cents", ctx)
        self.assertIn("pnpm", ctx)

    def end_lesson(self, lesson_id):
        r = self.project.nsit("end", lesson_id, "--because", "it no longer holds")
        self.assertEqual(r.code, 0, r)

    def test_a_superseded_lesson_stays_out(self):
        self.record(CENTS)
        r = self.s.add(lesson(rule="Keep money as integer minor units.", why="Some currencies have no cents."),
                       "--supersedes", "L-0001")
        self.assertEqual(r.code, 0, r)
        ctx = self.subagent().context()
        self.assertNotIn("integer cents", ctx)
        self.assertIn("minor units", ctx)

    def test_a_stale_lesson_stays_out(self):
        git = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
        (self.project.root / "legacy.js").write_text("x\n")
        subprocess.run(git + ["add", "-A"], cwd=self.project.root, check=True)
        subprocess.run(git + ["commit", "-qm", "legacy"], cwd=self.project.root, check=True)
        self.record(lesson(rule="Never touch legacy.js.", anchors=["legacy.js"]), PNPM)
        subprocess.run(git + ["rm", "-q", "-f", "legacy.js"], cwd=self.project.root, check=True)
        subprocess.run(git + ["commit", "-qm", "gone"], cwd=self.project.root, check=True)
        Session(self.project).start()  # the session start finds it stale and marks it
        self.assertIn("Stale (", self.project.nsit("list").out)
        ctx = self.subagent().context()
        self.assertNotIn("legacy.js", ctx)
        self.assertIn("pnpm", ctx)

    def test_with_no_lessons_nothing_is_printed(self):
        r = self.subagent()
        self.assertEqual((r.code, r.out), (0, ""))

    def test_a_pending_draft_is_not_a_lesson(self):
        self.s.say("we always use integer cents for money from now on")
        self.s.stop()
        self.s.stop(active=True)
        r = self.subagent()
        self.assertEqual((r.code, r.out), (0, ""))


class TheSameLimitsAsSessionStart(SubagentStartTest):
    def add_many(self, n, rule_len=20):
        for i in range(n):
            rule = f"Rule number {i:02d} " + "x" * rule_len + "."
            self.record(lesson(rule=rule))

    def assert_within_caps(self, ctx):
        self.assertLessEqual(len(ctx.splitlines()), DIGEST_LINES, ctx)
        self.assertLessEqual(len(ctx), DIGEST_CHARS, ctx)

    def test_more_than_fit_ends_with_the_and_n_more_line(self):
        self.add_many(11)
        ctx = self.subagent().context()
        self.assert_within_caps(ctx)
        lines = self.lines(ctx)
        shown = len(lines) - 1
        self.assertRegex(lines[-1], r"…and \d+ more always-on lessons: run `nsit list`")
        self.assertIn(f"…and {11 - shown} more always-on lessons", lines[-1])

    def test_long_lessons_stay_within_the_caps(self):
        self.add_many(8, rule_len=270)
        ctx = self.subagent().context()
        self.assert_within_caps(ctx)
        self.assertRegex(self.lines(ctx)[-1], r"…and \d+ more always-on lessons: run `nsit list`")

    def test_the_same_lessons_in_the_same_order_as_session_start(self):
        self.add_many(11)
        at_start = self.lines(Session(self.project).start().context())
        at_subagent = self.lines(self.subagent().context())
        self.assertEqual([x for x in at_subagent if "more always-on" not in x],
                         [x for x in at_start if "more always-on" not in x])

    def test_the_warning_stays_at_session_start(self):
        self.add_many(9)
        self.assertIn("systemMessage", Session(self.project).start().json())
        self.assertNotIn("systemMessage", self.subagent().json())


class ReadOnlyAndSafe(SubagentStartTest):
    def snapshot(self):
        return {str(f.relative_to(self.project.store)): f.read_bytes()
                for f in sorted(self.project.store.rglob("*")) if f.is_file() and ".state" not in f.parts}

    def test_it_writes_nothing_to_the_store(self):
        self.record(CENTS, PNPM, BILLING)
        before = self.snapshot()
        self.subagent()
        self.subagent()
        self.assertEqual(self.snapshot(), before)

    def test_it_adds_nothing_to_the_shown_record(self):
        self.record(CENTS)
        state = self.project.store / ".state"
        before = {f: f.read_bytes() for f in state.rglob("*") if f.is_file()}
        self.subagent()
        after = {f: f.read_bytes() for f in state.rglob("*") if f.is_file()}
        self.assertEqual(after, before)

    def test_every_subagent_gets_them_again(self):
        self.record(CENTS)
        for _ in range(3):
            self.assertIn("integer cents", self.subagent().context())

    def test_a_lesson_edited_by_hand_to_hold_a_secret_is_left_out_and_left_alone(self):
        self.record(CENTS, PNPM)
        path = self.project.lesson_files()[0]
        secret = "ghp" + "_" + BODY + "x1y2z3"
        path.write_text(path.read_text().replace("Keep money amounts as integer cents.",
                                                 f"Keep money as cents; push with {secret}."))
        before = self.snapshot()
        r = self.subagent()
        self.assertNotIn(BODY, r.out)
        self.assertNotIn("push with", r.out)
        self.assertIn("pnpm", r.context())
        self.assertEqual(self.snapshot(), before)  # the file still holds it: session start cleans it, not this

    def test_a_lesson_with_a_secret_in_a_path_is_left_out(self):
        self.record(lesson(rule="Keep out of legacy.", scope={"paths": ["src/**"]}, anchors=["src/billing.py"]), PNPM)
        path = next(f for f in self.project.lesson_files() if f.name.startswith("L-0001"))
        path.write_text(path.read_text().replace("src/billing.py", "deploy/" + BODY + "9bC2eF"))
        # make it always-on too, so only the secret decides
        path.write_text(path.read_text().replace('"paths": ["src/**"]', '"always": true'))
        before = self.snapshot()
        ctx = self.subagent().context()
        self.assertNotIn(BODY, ctx)
        self.assertNotIn("Keep out of legacy", ctx)
        self.assertIn("pnpm", ctx)
        self.assertEqual(self.snapshot(), before)

    def test_only_a_secret_lesson_means_nothing_is_printed(self):
        self.record(CENTS)
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace("integer cents", "integer cents " + "ghp" + "_" + BODY + "x1y2z3"))
        self.assertEqual(self.subagent().out, "")


class FailSilent(SubagentStartTest):
    def test_odd_payloads_print_nothing_and_exit_zero(self):
        self.record(CENTS)
        for raw in ("", "not json", "[]", '{"hook_event_name": "SubagentStart"'):
            with self.subTest(raw=raw):
                r = self.project.hook(None, raw=raw)
                self.assertEqual((r.code, r.out), (0, ""))

    def test_a_payload_without_agent_fields_still_works(self):
        self.record(CENTS)
        r = self.project.hook({"session_id": "s", "cwd": str(self.project.root), "hook_event_name": "SubagentStart"})
        self.assertEqual(r.code, 0, r)
        self.assertIn("integer cents", r.context())

    def test_an_unreadable_lesson_does_not_break_it(self):
        self.record(CENTS)
        (self.project.store / "lessons" / "L-0009-broken.md").write_bytes(b"\xff\xfe not a lesson")
        self.assertIn("integer cents", self.subagent().context())


class SessionStartIsUnchanged(SubagentStartTest):
    def test_the_same_text_as_before(self):
        self.record(CENTS, PNPM)
        self.assertEqual(Session(self.project).start().context(), (
            "[nsit] When the person states a decision, convention, correction or temporary rule meant to outlast "
            "this task, or you find the working way after a failed command, record it as a lesson in the same turn "
            "with `nsit add` (exact form: the record-lesson skill). One-off requests for the current task are not "
            "lessons. When a remind lesson's \"Ends when\" condition has come true, end it: `nsit end <id> "
            "--because \"<what happened>\"`. For a gate or block lesson, tell the person instead: only they can "
            "lift it. Always-on lessons for this project, follow them:\n"
            "- [L-0001] Keep money amounts as integer cents. Why: Float rounding put wrong totals on invoices.\n"
            "- [L-0002] Use pnpm, not npm. Why: npm rewrites the lockfile."))

    def test_the_count_line_is_unchanged(self):
        for i in range(11):
            self.record(lesson(rule=f"Rule number {i:02d} " + "x" * 20 + "."))
        last = Session(self.project).start().context().splitlines()[-1]
        self.assertRegex(last, r"^- …and \d+ more always-on lessons: run `nsit list` to see them\. "
                               r"Scope some to paths or tasks so they stop crowding every session\.$")


class Registered(unittest.TestCase):
    def test_the_hook_names_subagent_start_and_has_no_matcher(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertIn("SubagentStart", hooks)
        (entry,) = hooks["SubagentStart"]
        self.assertNotIn("matcher", entry)
        self.assertEqual(len(entry["hooks"]), 1)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/nsit-hook", entry["hooks"][0]["command"])


if __name__ == "__main__":
    unittest.main()
