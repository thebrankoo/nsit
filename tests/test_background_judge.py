"""Issue #5 (ADR 0004): a background model check for lessons said in passing. UserPromptSubmit starts a detached
judge on the redacted message and returns at once; its verdict (LESSON or NONE) is kept in `.claude/nsit/.state/`
by prompt_id; Stop sends Claude back once on a LESSON verdict or a high-precision pattern.

Seams: the hook dispatcher (payload in, stdout out), the files under `.claude/nsit/`, and the judge command,
replaceable through the environment variable NSIT_JUDGE (a shell command: it gets the judge prompt on stdin and
prints LESSON or NONE). "off" means no model call. Tests use fake judges; the real one is in tests/live/judge."""
import json
import os
import stat
import time
import unittest

from harness import REPO, PluginTest, Session

# Said in passing: no phrase pattern knows these (the point of the judge).
QUIET = "the staging box resets every night so the seed data is gone by morning. anyway, list the seed files"
QUIET2 = "oh and the billing service belongs to the payments team, ping them before changing its api. now fix the typo in README"
# A high-precision pattern ("from now on") and a low-precision one ("we name ... like").
CONFIDENT = "from now on we use pnpm, npm rewrites the lockfile. anyway, add a test script"
WEAK = "btw we name branches like feat/JIRA-123-slug. anyway, list the branches"
ORDINARY = "add a test script to package.json"


def blocked(result):
    if not result.out.strip():
        return None
    out = result.json()
    return out["reason"] if out.get("decision") == "block" else None


def says(word):
    """A fake judge that answers `word` for every message."""
    return f"echo {word}"


class Judged(PluginTest):
    """A session in a project whose judge is a fake command."""

    def judge(self, command, **extra):
        self.project.env_extra["NSIT_JUDGE"] = command
        self.project.env_extra.update(extra)
        self.s = Session(self.project)
        self.s.start()
        return self.s

    def say_and_wait(self, prompt):
        """The person says it; the judge finishes in the background; Claude's reply ends."""
        self.s.say(prompt)
        self.assertIsNotNone(self.project.wait_for_verdict(), "the judge wrote no verdict")


class Verdicts(Judged):
    def test_the_verdict_is_kept_by_prompt_id(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        files = self.project.verdict_files()
        self.assertEqual(len(files), 1)
        self.assertIn(self.s.prompt_id, files[0].name)
        self.assertEqual(json.loads(files[0].read_text())["verdict"], "LESSON")
        self.assertTrue(self.project.git_ignored(files[0].relative_to(self.project.root).as_posix()))

    def test_another_sessions_message_leaves_this_sessions_verdict(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        mine = self.project.verdict_files()
        other = Session(self.project)
        other.start()
        other.say("what does fees.js do?")
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertTrue(mine[0].exists())

    def test_none_is_kept_too(self):
        self.judge(says("NONE"))
        self.say_and_wait(QUIET)
        self.assertEqual(json.loads(self.project.verdict_files()[0].read_text())["verdict"], "NONE")

    def test_an_answer_with_words_around_it_still_counts(self):
        self.judge("echo '  lesson.'")
        self.say_and_wait(QUIET)
        self.assertEqual(json.loads(self.project.verdict_files()[0].read_text())["verdict"], "LESSON")

    def test_no_verdict_when_the_judge_fails_or_answers_nonsense(self):
        for command in ("exit 3", "echo I am not sure", "true", "echo LESSON; exit 1"):
            with self.subTest(command=command):
                self.judge(command)
                self.s.say(QUIET)
                time.sleep(0.8)
                self.assertEqual(self.project.verdict_files(), [])

    def test_a_judge_that_is_not_installed_is_no_problem(self):
        self.judge("no-such-judge-command-xyz")
        self.assertEqual(self.s.say(QUIET).out, "")
        time.sleep(0.5)
        self.assertEqual(self.project.verdict_files(), [])
        self.assertEqual(self.s.stop().out, "")


class StopWithAVerdict(Judged):
    def test_lesson_for_an_unflagged_message_blocks_once(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        reason = blocked(self.s.stop())
        self.assertIn("nsit add", reason)
        self.assertIn("nsit skip", reason)
        self.assertEqual(self.s.stop(active=True).out, "")
        self.assertEqual(self.s.stop().out, "")  # never twice in a turn

    def test_none_for_an_unflagged_message_does_not_block(self):
        self.judge(says("NONE"))
        self.say_and_wait(QUIET)
        self.assertEqual(self.s.stop().out, "")

    def test_recorded_in_the_turn_means_no_block(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        r = self.s.add({"rule": "The staging box resets nightly: never keep seed data there.",
                        "why": "It is gone by morning.", "source": {"by": "user", "words": QUIET},
                        "scope": {"always": True}})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.s.stop().out, "")

    def test_a_skip_means_no_block(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        self.project.nsit("skip", "--reason", "one-off request for this task")
        self.assertEqual(self.s.stop().out, "")

    def test_a_lesson_verdict_for_another_prompt_is_not_this_turns(self):
        # only the message section: the prompt also lists skipped remarks (ADR 0010), MARK-A's among them
        self.judge("sed -n '/^Message:/,$p' | grep -q MARK-A && echo LESSON || echo NONE")
        self.say_and_wait("MARK-A " + QUIET)
        self.project.nsit("skip", "--reason", "one-off request")
        self.s.stop()
        self.s.say("list the seed files")  # a new turn: the judge has not answered it yet
        self.assertEqual(self.s.stop().out, "")

    def test_a_lesson_verdict_does_not_nudge_in_the_same_turn(self):
        self.judge(says("LESSON"))
        self.assertEqual(self.s.say(QUIET).out, "")  # only a phrase pattern nudges: the judge comes later

    def test_none_does_not_cancel_a_high_precision_pattern(self):
        self.judge(says("NONE"))
        self.say_and_wait(CONFIDENT)
        self.assertIn("nsit add", blocked(self.s.stop()))

    def test_none_keeps_a_weak_pattern_from_blocking_and_from_drafting(self):
        self.judge(says("NONE"))
        self.assertIn("nsit add", self.s.say(WEAK).context())  # the nudge is still given: it is free
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertEqual(self.s.stop().out, "")
        self.s.say(ORDINARY)
        Session(self.project).start()
        self.assertEqual(self.project.draft_files(), [])

    def test_lesson_confirms_a_weak_pattern(self):
        self.judge(says("LESSON"))
        self.say_and_wait(WEAK)
        self.assertIn("nsit add", blocked(self.s.stop()))

    def test_a_lesson_that_ignored_the_send_back_becomes_a_draft(self):
        self.judge(says("LESSON"))
        self.say_and_wait(QUIET)
        self.s.stop()
        self.s.stop(active=True)
        files = self.project.draft_files()
        self.assertEqual(len(files), 1)
        self.assertIn("seed data", files[0].read_text())


class WithoutAVerdict(Judged):
    """The judge failed, is slow, or is off: Stop behaves as in #4 on the high-precision patterns alone."""

    def check_fallback(self):
        self.s.say(QUIET)
        self.assertEqual(self.s.stop().out, "")  # no pattern, no verdict: nothing to go on
        self.s.say(WEAK)
        self.assertEqual(self.s.stop().out, "")  # a weak pattern alone does not send Claude back
        self.s.say(CONFIDENT)
        self.assertIn("nsit add", blocked(self.s.stop()))
        self.assertEqual(self.s.stop(active=True).out, "")

    def test_judge_fails(self):
        self.judge("exit 1")
        self.check_fallback()

    def test_judge_not_finished_and_the_hooks_stay_quick(self):
        self.judge("sleep 30; echo LESSON", NSIT_JUDGE_TIMEOUT="3")
        t0 = time.monotonic()
        self.check_fallback()
        self.assertLess(time.monotonic() - t0, 6, "three turns of hooks with a judge stuck for 30 s")

    def test_judge_off(self):
        self.judge("off")
        self.check_fallback()
        self.assertEqual(self.project.verdict_files(), [])

    def test_a_remark_flagged_by_a_weak_pattern_is_still_drafted_without_a_verdict(self):
        self.judge("exit 1")
        self.s.say(WEAK)
        self.s.stop()
        self.s.end()  # the session ends: a remark nobody completed is kept
        self.assertEqual(len(self.project.draft_files()), 1)

    def test_a_verdict_that_comes_after_stop_still_drafts_the_remark(self):
        self.judge("sleep 1.5; echo LESSON")
        self.s.say(QUIET)
        self.assertEqual(self.s.stop().out, "")  # too early
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.s.say(ORDINARY)  # the next message settles the last turn
        self.assertEqual(len(self.project.draft_files()), 1)


class NeverWaits(Judged):
    def test_user_prompt_submit_returns_without_waiting_and_closes_its_pipes(self):
        # A hook that starts a background process without redirecting its streams waits for it (issue #17):
        # subprocess.run only returns once every holder of the stdout pipe has let go of it.
        self.judge("sleep 30", NSIT_JUDGE_TIMEOUT="5")
        t0 = time.monotonic()
        self.s.say(QUIET)
        self.assertLess(time.monotonic() - t0, 1.0)

    def test_the_prompt_hook_is_as_fast_with_a_judge_as_without(self):
        self.judge("sleep 30", NSIT_JUDGE_TIMEOUT="5")
        t0 = time.monotonic()
        for _ in range(3):
            self.s.say(QUIET)
        self.assertLess(time.monotonic() - t0, 3.0)


class WhatTheJudgeIsGiven(Judged):
    def capture(self):
        return self.project.root.parent / "judge-input.txt"

    def test_the_text_is_redacted(self):
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        key = "sk-" + "ant-" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"
        self.judge(f"cat > '{self.capture()}'; echo NONE")
        self.s.say(f"the deploy uses {token} and {key} for the staging api, rotate them monthly")
        self.assertIsNotNone(self.project.wait_for_verdict())
        text = self.capture().read_text()
        self.assertIn("the deploy uses", text)  # the message itself is there
        self.assertIn("[REDACTED:", text)
        for secret in (token, key, "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"):
            self.assertNotIn(secret, text)

    def test_nothing_is_kept_that_holds_a_secret(self):
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        self.judge(f"cat > '{self.capture()}'; echo LESSON")
        self.s.say(f"use {token} for the registry")
        self.assertIsNotNone(self.project.wait_for_verdict())
        for f in self.project.store.rglob("*"):
            if f.is_file():
                self.assertNotIn("a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8", f.read_text(errors="replace"), f)

    def test_a_long_message_is_clipped(self):
        self.judge(f"cat > '{self.capture()}'; echo NONE")
        self.s.say("word " * 20000)
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertLess(len(self.capture().read_text()), 12000)

    def test_a_blank_message_is_not_sent(self):
        self.judge(f"cat > '{self.capture()}'; echo NONE")
        self.s.say("   \n ")
        time.sleep(0.8)
        self.assertFalse(self.capture().exists())

    def test_the_judge_does_not_run_in_the_project(self):
        self.judge("pwd > '%s'; echo NONE" % self.capture())
        self.s.say(QUIET)
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertNotEqual(os.path.realpath(self.capture().read_text().strip()), str(self.project.root))

    def test_a_judge_that_loads_the_plugin_again_does_nothing(self):
        # A nested `claude -p` that loaded this plugin would start a judge of its own, without end.
        self.judge(f"cat > '{self.capture()}'; echo NONE")
        self.s.say(QUIET)
        self.assertIsNotNone(self.project.wait_for_verdict())
        nested = self.project.hook({"hook_event_name": "UserPromptSubmit", "session_id": "nested",
                                    "cwd": str(self.project.root), "prompt": CONFIDENT, "prompt_id": "inner"},
                                   env=self.project.env(CLAUDE_PROJECT_DIR=str(self.project.root),
                                                        CLAUDE_PLUGIN_ROOT=str(self.project.root), NSIT_JUDGING="1"))
        self.assertEqual(nested.out, "")
        self.assertEqual(self.project.turn()["prompt_id"], self.s.prompt_id)  # the real turn is untouched

    def test_old_verdicts_do_not_pile_up(self):
        self.judge(says("NONE"))
        self.say_and_wait(QUIET)
        self.s.say(ORDINARY)
        time.sleep(0.8)
        self.assertLessEqual(len(self.project.verdict_files()), 1)

    def test_a_verdict_survives_a_compaction_mid_turn(self):
        self.judge("sleep 1; echo LESSON")
        self.s.say(QUIET)
        self.s.compact()
        self.assertIsNotNone(self.project.wait_for_verdict())
        self.assertIn("nsit add", blocked(self.s.stop()))


class TheDefaultJudge(PluginTest):
    """With no NSIT_JUDGE, the judge is a headless `claude -p` on Haiku. A fake `claude` on PATH stands in."""

    def fake_claude(self, answer="LESSON"):
        bin_dir = self.project.root.parent / "fakebin"
        bin_dir.mkdir()
        log = self.project.root.parent / "claude-call.json"
        script = bin_dir / "claude"
        script.write_text("#!/usr/bin/env python3\nimport json, os, sys\n"
                          f"json.dump({{'argv': sys.argv[1:], 'stdin': sys.stdin.read(), 'cwd': os.getcwd(),\n"
                          "           'env': {k: v for k, v in os.environ.items() if k.startswith(('NSIT', 'CLAUDE', 'ENABLE'))}},\n"
                          f"          open({str(log)!r}, 'w'))\nprint({answer!r})\n")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        return bin_dir, log

    def run_with(self, prompt, judge=None):
        bin_dir, log = self.fake_claude()
        extra = {"PATH": f"{bin_dir}:{os.environ['PATH']}"}
        self.project.env_extra.pop("NSIT_JUDGE")
        if judge is not None:
            self.project.env_extra["NSIT_JUDGE"] = judge
        self.project.env_extra.update(extra)
        s = Session(self.project)
        s.start()
        s.say(prompt)
        return s, log

    def test_it_asks_haiku_headless_with_nothing_loaded(self):
        s, log = self.run_with(QUIET)
        self.assertIsNotNone(self.project.wait_for_verdict())
        call = json.loads(log.read_text())
        argv = call["argv"]
        self.assertIn("-p", argv)
        self.assertEqual(argv[argv.index("--model") + 1], "haiku")
        self.assertEqual(argv[argv.index("--tools") + 1], "")  # no tools: it can only answer
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")  # no user setup, no plugins, no hooks
        self.assertIn("--no-session-persistence", argv)  # no transcript of the judge's call in /resume
        self.assertIn("the staging box resets every night", call["stdin"])
        self.assertEqual(call["env"].get("NSIT_JUDGING"), "1")
        self.assertEqual(call["env"].get("CLAUDE_CODE_DISABLE_AUTO_MEMORY"), "1")
        self.assertNotEqual(os.path.realpath(call["cwd"]), str(self.project.root))
        self.assertIn("nsit add", blocked(s.stop()))

    def test_the_judge_prompt_asks_for_one_word(self):
        s, log = self.run_with(QUIET)
        self.assertIsNotNone(self.project.wait_for_verdict())
        stdin = json.loads(log.read_text())["stdin"]
        self.assertIn("LESSON", stdin)
        self.assertIn("NONE", stdin)

    def test_off_makes_no_model_call(self):
        s, log = self.run_with(QUIET, judge="off")
        time.sleep(1.0)
        self.assertFalse(log.exists())
        self.assertEqual(self.project.verdict_files(), [])


class Readme(unittest.TestCase):
    def test_the_readme_explains_the_model_call(self):
        text = (REPO / "README.md").read_text()
        low = text.lower()
        for needle in ("haiku", "claude -p", "redact", "nsit_judge", "background"):
            self.assertIn(needle, low, f"README does not mention {needle!r}")


if __name__ == "__main__":
    unittest.main()
