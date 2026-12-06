"""Issue #27 (ADR 0010): a remark Claude skipped, said again, becomes a lesson.

`nsit skip` keeps the person's words (redacted, gitignored, the newest 20) as a skipped remark. The judge gets them
numbered with each typed message and may answer RETURNING <n>. At Stop a returning remark sends Claude back once,
even after a skip, quoting the earlier words; a second skip is final and adds a telling, not a copy. Recording the
lesson drops the remark.

Seams: the hook dispatcher, the `nsit` CLI, the files under `.claude/nsit/`, and the judge command (NSIT_JUDGE)."""
import json
import random
import string

from harness import PluginTest, Session, lesson

ANDROID = "Don't implement Android, iOS only: I'll make parity tickets for Android later. Add getBook to the repository."
ANDROID_AGAIN = "dont implement adntoid just do pairity tickets. add a verse count to the repository"
OTHER = "rename the cart helper to subtotal"

# The fake judge answers RETURNING 1 once it is shown skipped remarks, and LESSON before that.
RETURNS_FIRST = "if grep -q '^Earlier in this project'; then echo 'RETURNING 1'; else echo LESSON; fi"


def blocked(result):
    if not result.out.strip():
        return None
    out = result.json()
    return out["reason"] if out.get("decision") == "block" else None


class Remarks(PluginTest):
    def judge(self, command):
        self.project.env_extra["NSIT_JUDGE"] = command
        return self.session()

    def session(self):
        self.s = Session(self.project)
        self.s.start()
        return self.s

    def say_and_wait(self, prompt):
        self.s.say(prompt)
        self.assertIsNotNone(self.project.wait_for_verdict(), "the judge wrote no verdict")

    def skip(self):
        r = self.project.nsit("skip", "--reason", "one-off for this task")
        self.assertEqual(r.code, 0, r)
        return r

    def remarks_file(self):
        return self.project.root / ".claude" / "nsit" / "remarks.json"

    def remarks(self):
        f = self.remarks_file()
        return json.loads(f.read_text())["remarks"] if f.exists() else []

    def said_and_skipped(self, prompt=ANDROID):
        """One session: the person says it, the judge answers, Claude skips, the turn ends."""
        self.say_and_wait(prompt)
        self.skip()
        self.assertIsNone(blocked(self.s.stop()), "a first skip is final")


class KeepingSkippedRemarks(Remarks):
    def test_a_skip_keeps_the_persons_words_on_this_machine_only(self):
        self.judge("echo LESSON")
        self.said_and_skipped()
        kept = self.remarks()
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["words"], ANDROID)
        self.assertEqual(kept[0]["judge"], "LESSON", "the judge's call is kept with it")
        self.assertTrue(self.project.git_ignored(".claude/nsit/remarks.json"))
        self.assertNotIn("parity tickets", json.dumps(self.project.log()), "the committed log never holds them")

    def test_a_skip_with_no_judge_still_keeps_the_words(self):
        self.session()
        self.s.say(ANDROID)
        self.skip()
        self.assertEqual([r["words"] for r in self.remarks()], [ANDROID])
        self.assertIsNone(self.remarks()[0]["judge"])

    def test_secrets_in_the_words_are_redacted(self):
        token = "ghp_" + "".join(random.choices(string.ascii_letters + string.digits, k=36))
        self.session()
        self.s.say(f"use the token {token} for the deploy, just this once")
        self.skip()
        text = self.remarks_file().read_text()
        self.assertNotIn(token, text)
        self.assertIn("REDACTED", text)

    def test_only_the_newest_20_are_kept_newest_first(self):
        self.session()
        for n in range(23):
            self.s.say(f"remark number {n} for this task only")
            self.skip()
            self.s.stop()
        words = [r["words"] for r in self.remarks()]
        self.assertEqual(len(words), 20)
        self.assertEqual(words[0], "remark number 22 for this task only")
        self.assertEqual(words[-1], "remark number 3 for this task only")

    def test_skipping_the_same_turn_twice_keeps_one_remark(self):
        self.session()
        self.s.say(ANDROID)
        self.skip()
        self.skip()
        self.assertEqual(len(self.remarks()), 1)

    def test_they_survive_a_new_session(self):
        self.session()
        self.s.say(ANDROID)
        self.skip()
        self.s.stop()
        self.session()
        self.assertEqual(len(self.remarks()), 1)


class TheJudgeSeesThem(Remarks):
    def test_the_judge_is_shown_the_skipped_remarks_numbered(self):
        seen = self.project.root.parent / "prompt.txt"
        self.judge(f"cat > '{seen}'; echo NONE")
        self.said_and_skipped()
        self.say_and_wait(OTHER)
        prompt = seen.read_text()
        self.assertIn("Earlier in this project", prompt)
        self.assertIn(f"1. <<<{ANDROID}>>>", prompt)
        self.assertIn("RETURNING <number>", prompt)
        self.assertTrue(prompt.rstrip().endswith(f"<<<\n{OTHER}\n>>>"), "the new message comes last")

    def test_with_nothing_skipped_the_prompt_is_as_before(self):
        seen = self.project.root.parent / "prompt.txt"
        self.judge(f"cat > '{seen}'; echo NONE")
        self.say_and_wait(OTHER)
        prompt = seen.read_text()
        self.assertNotIn("Earlier in this project", prompt)
        self.assertIn("Reply with exactly one word: LESSON or NONE.", prompt)

    def test_returning_names_the_remark_it_repeats(self):
        self.judge(RETURNS_FIRST)
        self.said_and_skipped()
        self.say_and_wait(ANDROID_AGAIN)
        verdict = json.loads(self.project.verdict_files()[0].read_text())
        self.assertEqual(verdict["verdict"], "RETURNING")
        self.assertEqual(verdict["remark"], self.remarks()[0]["id"])

    def test_returning_a_number_it_was_not_shown_counts_as_a_lesson(self):
        self.judge("if grep -q '^Earlier in this project'; then echo 'RETURNING 7'; else echo LESSON; fi")
        self.said_and_skipped()
        self.say_and_wait(ANDROID_AGAIN)
        self.assertEqual(json.loads(self.project.verdict_files()[0].read_text())["verdict"], "LESSON")


class SaidAgain(Remarks):
    def test_a_returning_remark_sends_claude_back_even_after_a_skip(self):
        self.judge(RETURNS_FIRST)
        self.said_and_skipped()
        self.session()  # a later session
        self.say_and_wait(ANDROID_AGAIN)
        self.skip()
        reason = blocked(self.s.stop())
        self.assertIsNotNone(reason, "the second telling is enough")
        self.assertIn("said this before", reason)
        self.assertIn(ANDROID, reason, "Claude is shown the earlier words")
        self.assertIn("2026-12-05", reason)
        self.assertIn("took it for a lesson even then", reason)
        self.assertIn("telling 2", reason)

    def test_a_second_skip_is_final_and_adds_a_telling_not_a_copy(self):
        self.judge(RETURNS_FIRST)
        self.said_and_skipped()
        self.session()
        self.say_and_wait(ANDROID_AGAIN)
        self.skip()
        self.assertIsNotNone(blocked(self.s.stop()))
        self.skip()
        self.assertIsNone(blocked(self.s.stop(active=True)))
        kept = self.remarks()
        self.assertEqual(len(kept), 1, "one remark, told twice")
        self.assertEqual(len(kept[0]["prompts"]), 2)
        self.assertEqual(kept[0]["words"], ANDROID, "the first words stay")

    def test_unrecorded_returning_remark_gets_the_returning_send_back(self):
        self.judge(RETURNS_FIRST)
        self.said_and_skipped()
        self.say_and_wait(ANDROID_AGAIN)
        reason = blocked(self.s.stop())
        self.assertIn(ANDROID, reason)

    def test_recording_the_lesson_drops_the_remark(self):
        self.judge(RETURNS_FIRST)
        self.said_and_skipped()
        remark_id = self.remarks()[0]["id"]
        self.say_and_wait(ANDROID_AGAIN)
        self.skip()
        self.assertIsNotNone(blocked(self.s.stop()))
        r = self.s.add(lesson(rule="Implement features on iOS only; Android gets parity tickets, not code.",
                              why="The person handles Android through parity tickets later.",
                              source={"by": "user", "words": ANDROID_AGAIN}))
        self.assertEqual(r.code, 0, r)
        self.assertIsNone(blocked(self.s.stop(active=True)))
        self.assertEqual(self.remarks(), [])
        self.assertIn(remark_id, [e["remark"] for e in self.project.log() if e["action"] == "remark-to-lesson"])

    def test_no_verdict_leaves_a_skip_final(self):
        self.session()
        self.s.say(ANDROID)
        self.skip()
        self.s.stop()
        self.s.say(ANDROID_AGAIN)  # the judge is off: nothing can tell it returns
        self.skip()
        self.assertIsNone(blocked(self.s.stop()))
        self.assertEqual(len(self.remarks()), 2)
