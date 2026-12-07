"""Issue #16: only a typed message teaches. A message Claude Code starts on its own (a background agent reporting
back, another session's message, a scheduled run) is never a lesson, a draft, a nudge, a send-back, a judge
call or a repeated correction. It still gets the task-scoped lessons that match its text.

How the plugin tells (first answer wins, ADR 0009): the payload's `source` field, a known wrapper at the start of
the prompt, a scheduled prompt of this session (hashes of the last Stop's `session_crons`). No answer: typed.

Seams: the hook dispatcher (payload in, stdout out) and the files under `.claude/nsit/`. All text is made up.
"""
import json
import time
import unittest

from harness import PluginTest, Session, lesson

SAID = "from now on always run pnpm instead of npm in this repo."  # a high-precision pattern ("from now on")
AGAIN = "I told you already, keep money as integer cents everywhere."  # a repeated correction of MONEY
MONEY = lesson(rule="Keep money amounts as integer cents.", scope={"paths": ["src/billing/**"]},
               source={"by": "user", "words": "keep money as integer cents everywhere"},
               target="parseFloat", polarity="forbid")
CHECKOUT = lesson(rule="Checkout totals are computed on the server.", scope={"tasks": ["checkout", "cart"]})
BODY = "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"  # long enough for every token shape
SECRET = "ghp" + "_" + BODY + "x1y2z3"

# kind -> the text Claude Code gives the hook for that source, with the body in the middle
WRAPPED = {
    "task-notification": "<task-notification>\n<task-id>a1b2c3</task-id>\n<status>completed</status>\n<result>{}</result>\n</task-notification>",
    "peer": "Another Claude session sent a message:\n{}",
    "peer ": "Another Claude session sent a message while you were working:\n{}",
    "peer  ": "A peer session sent a message while you were working:\n{}",
    "agent-message": '<agent-message from="helper-1">{}</agent-message>',
    "cross-session-message": '<cross-session-message from="s-2" from-name="other">{}</cross-session-message>',
    "auto-continuation": "Your claude.ai usage limit has reset. {}",
    "auto-continuation ": "Your claude.ai usage is available again. {}",
    "channel": '<channel source="chat-bridge">{}</channel>',
    "observer-activity": "Activity was observed in the bound conversation. {}",
}
EXPECTED_KIND = {"agent-message": "peer", "cross-session-message": "peer"}
NOT_TYPED_SOURCES = ("system", "loop_wakeup", "schedule_wakeup", "poll_event")


def kind_of(name):
    name = name.strip()
    return EXPECTED_KIND.get(name, name)


def wrapped(name, body):
    return WRAPPED[name].format(body)


class Typed(PluginTest):
    def setUp(self):
        super().setUp()
        # A fake judge: a message about pnpm is a lesson, and each such run is logged (the typed turn's own words are not)
        self.project.env_extra["NSIT_JUDGE"] = (
            f"m=$(cat); case \"$m\" in *pnpm*) echo ran >> '{self.project.root.parent}/judge.log'; echo LESSON;; *) echo NONE;; esac")
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")  # the typed turn that is current
        r = self.s.add(MONEY)
        self.assertEqual(r.code, 0, r)
        self.s.add(CHECKOUT)

    # --- what a person or grader can see ---

    def judge_runs(self):
        f = self.project.root.parent / "judge.log"
        return len(f.read_text().splitlines()) if f.exists() else 0

    def skips(self, session=None):
        """The skip record's lines of this session (`session`, else the current one)."""
        sid = (session or self.s).id
        return [s for s in self.all_skips() if s["session_id"] == sid]

    def all_skips(self):
        f = self.project.store / ".state" / "skipped.jsonl"
        return [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []

    def violations(self, lid="L-0001"):
        return self.project.field(lid, "violations")

    def kept_text(self):
        return "\n".join(f.read_text() for f in self.project.store.rglob("*") if f.is_file())

    def nudged(self, r):
        return "nsit add" in (r.context() or "")

    def fresh(self):
        """A new session with a typed turn current (the end of the last one deleted its folder)."""
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def assert_not_typed(self, text, source=None):
        """Say `text` as a message that was not typed and check that nothing was learned from it. Returns the
        skips recorded (the session ends here, which clears them)."""
        turn_before = self.project.turn()
        r = self.s.say(text, source=source)
        self.assertEqual(r.code, 0, r)
        self.assertFalse(self.nudged(r), r.context())
        self.assertEqual(self.project.turn(), turn_before, "a message that was not typed replaced the current turn")
        self.assertEqual(self.violations(), 0)
        self.assertEqual(self.s.stop().out, "", "a message that was not typed was sent back at its Stop")
        skips = self.skips()
        self.s.end()  # the session ends: nothing may be kept as a draft
        self.assertEqual(self.project.draft_files(), [])
        return skips


class WhichMessagesAreTyped(Typed):
    def test_source_system_loop_schedule_and_poll_event_are_not_typed(self):
        for source in NOT_TYPED_SOURCES:
            with self.subTest(source=source):
                self.fresh()
                (skip,) = self.assert_not_typed(SAID, source=source)
                self.assertEqual((skip["kind"], skip["signal"]), (source, "source"))

    def test_each_wrapper_is_detected_by_its_text_alone(self):
        for name in WRAPPED:
            with self.subTest(wrapper=name):
                self.fresh()
                (skip,) = self.assert_not_typed(wrapped(name, SAID))
                self.assertEqual((skip["kind"], skip["signal"]), (kind_of(name), "wrapper"))

    def test_a_wrapper_may_follow_leading_whitespace_and_is_case_sensitive(self):
        (skip,) = self.assert_not_typed("\n  " + wrapped("peer", SAID))
        self.assertEqual(skip["signal"], "wrapper")
        self.fresh()
        r = self.s.say(wrapped("peer", SAID).lower())  # not on the list: typed
        self.assertTrue(self.nudged(r))
        r = self.s.say("I read this: " + wrapped("channel", SAID))  # not at the very start: typed
        self.assertTrue(self.nudged(r))

    def test_source_user_or_sdk_is_typed(self):
        for source in ("user", "sdk"):
            with self.subTest(source=source):
                r = self.s.say(SAID, source=source)
                self.assertTrue(self.nudged(r))
                self.assertEqual(self.project.turn()["prompt"], SAID)
        self.assertEqual(self.skips(), [])

    def test_source_user_wins_over_a_wrapper_because_the_first_signal_wins(self):
        r = self.s.say(wrapped("peer", SAID), source="user")
        self.assertTrue(self.nudged(r))
        self.assertEqual(self.skips(), [])

    def test_a_source_not_on_the_list_gives_no_answer_so_the_wrapper_decides(self):
        (skip,) = self.assert_not_typed(wrapped("task-notification", SAID), source="brand-new")
        self.assertEqual(skip["signal"], "wrapper")
        self.fresh()
        r = self.s.say(SAID, source="brand-new")
        self.assertTrue(self.nudged(r))
        r = self.s.say(SAID, source=42)  # not even a string
        self.assertTrue(self.nudged(r))

    def test_no_signal_at_all_is_exactly_todays_behaviour(self):
        r = self.s.say(AGAIN)
        self.assertIn("L-0001", r.context())
        self.assertEqual(self.violations(), 1)
        r = self.s.say(SAID)
        self.assertTrue(self.nudged(r))
        self.assertEqual(self.project.turn()["prompt"], SAID)
        self.assertIn("nsit add", self.s.stop().json()["reason"])
        self.assertEqual(self.skips(), [])
        self.assertIsNotNone(self.project.wait_for_verdict())


class NothingIsLearnedFromAMessageThatWasNotTyped(Typed):
    def test_no_nudge_no_turn_no_draft_no_send_back_no_violation_for_every_kind(self):
        for name in WRAPPED:
            with self.subTest(wrapper=name):
                self.fresh()
                self.assert_not_typed(wrapped(name, SAID + " " + AGAIN))
        for source in NOT_TYPED_SOURCES:
            with self.subTest(source=source):
                self.fresh()
                self.assert_not_typed(SAID + " " + AGAIN, source=source)
        self.assertEqual(self.violations(), 0)
        self.assertEqual(len(self.project.lesson_files()), 2)  # no lesson either

    def test_the_judge_is_never_started_for_it(self):
        self.assert_not_typed(wrapped("task-notification", SAID))
        self.fresh()
        self.assert_not_typed(SAID, source="schedule_wakeup")
        time.sleep(0.5)
        self.assertEqual(self.judge_runs(), 0)
        self.assertEqual(self.project.verdict_files(), [])
        self.fresh()  # a typed one does start it
        self.s.say(SAID)
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertEqual(self.judge_runs(), 1)

    def test_a_scoped_lesson_that_matches_its_text_is_still_injected(self):
        r = self.s.say(wrapped("task-notification", "the checkout page needs work, " + SAID))
        self.assertIn("Checkout totals are computed on the server.", r.context())
        self.assertNotIn("nsit add", r.context())
        self.assertEqual(len(self.skips()), 1)
        r = self.s.say("the cart is broken", source="schedule_wakeup")
        self.assertIsNone(r.context())  # shown once already: not again
        self.assertEqual(self.s.add(lesson(rule="Cart totals round half up.", scope={"tasks": ["cart", "rounding"]}), "--distinct").code, 0)
        r = self.s.say("fix the cart rounding", source="loop_wakeup")
        self.assertIn("Cart totals round half up.", r.context())

    def test_a_typed_flagged_message_followed_by_one_that_was_not_typed_is_left_alone(self):
        self.s.say(SAID)
        typed_id = self.s.prompt_id
        self.assertIsNotNone(self.project.wait_for_verdict())
        before = self.project.turn(), [f.name for f in self.project.verdict_files()]
        self.assert_not_typed_keeps_session(wrapped("task-notification", AGAIN))
        self.assertEqual((self.project.turn(), [f.name for f in self.project.verdict_files()]), before)
        self.assertEqual(self.project.draft_files(), [])  # not flushed
        self.assertEqual(self.s.stop().out, "")  # the report's own Stop
        self.s.prompt_id = typed_id  # the typed message's Stop is handled as before
        out = self.s.stop()
        self.assertIn("nsit add", out.json()["reason"])
        self.s.end()
        self.assertEqual(len(self.project.draft_files()), 1)
        self.assertIn("pnpm", self.project.draft_files()[0].read_text())

    def assert_not_typed_keeps_session(self, text):
        r = self.s.say(text)
        self.assertFalse(self.nudged(r), r.context())


class Skips(Typed):
    def test_a_skip_is_recorded_with_time_session_prompt_kind_and_signal_and_never_the_text(self):
        self.s.say(wrapped("peer", SAID))
        (skip,) = self.skips()
        self.assertEqual(skip, {"time": "2026-12-05T10:00:00Z", "session_id": self.s.id,
                                "prompt_id": self.s.prompt_id, "kind": "peer", "signal": "wrapper"})
        self.assertNotIn("pnpm", (self.project.store / ".state" / "skipped.jsonl").read_text())
        self.assertTrue(self.project.git_ignored(".claude/nsit/.state/skipped.jsonl"))

    def test_the_record_grows_one_line_per_skip_and_keeps_the_newest_200(self):
        self.s.say(wrapped("peer", SAID))
        self.s.say(SAID, source="system")
        self.assertEqual([s["signal"] for s in self.skips()], ["wrapper", "source"])
        other = Session(self.project)
        other.start()  # shared by every session: another start leaves it
        self.assertEqual(len(self.skips()), 2)
        f = self.project.store / ".state" / "skipped.jsonl"
        f.write_text(f.read_text() * 100)
        other.say(SAID, source="system")
        self.assertEqual(len(self.all_skips()), 200)
        self.assertEqual(self.all_skips()[-1]["session_id"], other.id)

    def test_a_secret_in_a_skipped_message_is_stored_nowhere(self):
        for text in (wrapped("task-notification", "use " + SECRET + " " + SAID), "use " + SECRET):
            self.s.say(text, source=None if text.startswith("<") else "system")
        self.assertNotIn(BODY, self.kept_text())
        self.assertEqual(len(self.skips()), 2)

    def test_a_secret_in_a_scheduled_prompt_is_stored_nowhere(self):
        cron = "deploy with " + SECRET
        self.s.stop(session_crons=[cron])
        self.assertNotIn(BODY, self.kept_text())
        self.s.say(cron)
        self.assertEqual(self.skips()[0]["kind"], "scheduled")
        self.assertNotIn(BODY, self.kept_text())
        self.assertNotIn("deploy with", self.kept_text())


class ScheduledRuns(Typed):
    CRON = "never push to main, and say so in the daily summary"

    def test_the_text_of_a_scheduled_prompt_of_this_session_is_not_typed(self):
        self.s.stop(session_crons=[self.CRON])
        (skip,) = self.assert_not_typed(self.CRON)
        self.assertEqual((skip["kind"], skip["signal"]), ("scheduled", "session_crons"))

    def test_a_scheduled_run_that_repeats_a_lesson_counts_no_violation(self):
        again = "I told you already, keep money as integer cents everywhere"  # as a scheduled prompt, e.g. /loop
        self.s.stop(session_crons=[again])
        self.assert_not_typed(again)  # checks the violation count too
        self.fresh()
        self.assertEqual(self.violations(), 0)
        self.assertIn("L-0001", self.s.say(again).context())  # typed: it counts
        self.assertEqual(self.violations(), 1)

    def test_the_same_text_with_no_earlier_stop_is_typed(self):
        r = self.s.say(self.CRON)
        self.assertTrue(self.nudged(r))
        self.assertEqual(self.skips(), [])

    def test_whitespace_does_not_matter(self):
        self.s.stop(session_crons=["never push to main,\n  and say so in the daily summary\n"])
        self.assert_not_typed("  " + self.CRON)

    def test_another_sessions_scheduled_prompts_do_not_count(self):
        Session(self.project).stop(session_crons=[self.CRON])
        r = self.s.say(self.CRON)
        self.assertTrue(self.nudged(r))
        self.assertEqual(self.skips(), [])

    def test_a_stop_replaces_the_list_and_an_empty_list_clears_it(self):
        self.s.stop(session_crons=[self.CRON])
        self.s.stop(session_crons=["something else entirely"])
        self.assertTrue(self.nudged(self.s.say(self.CRON)))  # replaced: no longer listed
        self.s.stop(session_crons=[self.CRON])
        self.s.stop(session_crons=[])  # a one-shot that fired is gone from the list
        self.assertTrue(self.nudged(self.s.say(self.CRON)))

    def test_a_stop_without_session_crons_keeps_the_list(self):
        self.s.stop(session_crons=[self.CRON])
        self.s.stop()
        self.s.stop(session_crons=None)
        self.assert_not_typed(self.CRON)

    def test_a_stored_prompt_of_1000_characters_matches_a_longer_one(self):
        stored = (self.CRON + " ").ljust(1000, "x")
        self.assertEqual(len(stored), 1000)
        self.s.stop(session_crons=[stored])
        self.assert_not_typed(stored + " and the rest that was cut off")

    def test_a_shorter_stored_prompt_does_not_match_a_longer_one(self):
        self.s.stop(session_crons=[self.CRON])
        r = self.s.say(self.CRON + " and then also push the release branch")
        self.assertTrue(self.nudged(r))

    def test_compaction_keeps_the_list_and_a_startup_clears_it(self):
        self.s.stop(session_crons=[self.CRON])
        self.s.compact()
        self.assert_not_typed(self.CRON)  # ends in a startup
        self.assertTrue(self.nudged(self.s.say(self.CRON)))

    def test_the_list_is_hashes_not_text(self):
        self.s.stop(session_crons=[self.CRON])
        self.assertNotIn("daily summary", self.kept_text())
        self.assertNotIn("push to main", self.kept_text())

    def test_odd_session_crons(self):
        def stop_with(session_crons):
            return self.project.hook({"session_id": self.s.id, "cwd": str(self.project.root), "hook_event_name": "Stop",
                                      "prompt_id": self.s.prompt_id, "session_crons": session_crons})
        self.s.stop(session_crons=[self.CRON])
        self.assertEqual(stop_with("nope").code, 0)  # not a list: the list stays
        self.assert_not_typed(self.CRON)
        self.fresh()
        self.s.stop(session_crons=[self.CRON])
        self.assertEqual(stop_with([None, 3, {"prompt": 5}, {"id": "x"}, {"prompt": ""}]).code, 0)  # nothing usable: replaces it
        self.assertTrue(self.nudged(self.s.say(self.CRON)))


if __name__ == "__main__":
    unittest.main()
