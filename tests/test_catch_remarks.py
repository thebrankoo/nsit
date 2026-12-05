"""Issue #4: decisions and corrections said in passing are caught: nudge in the same turn, one send-back at
Stop, then a draft. Seams: the hook dispatcher (payload in, stdout out), the `nsit` CLI, and the files kept
under `.claude/nsit/`."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness import Project, PluginTest, Session, lesson

CORPORA = Path(__file__).resolve().parent / "corpora"
REMARK = "from now on we use pnpm, npm rewrites the lockfile. anyway, add a test script"
ORDINARY = "add a test script to package.json"


def blocked(result):
    """The send-back reason if the Stop hook blocked, else None."""
    if not result.out.strip():
        return None
    out = result.json()
    return out["reason"] if out.get("decision") == "block" else None


class Nudge(PluginTest):
    def test_a_flagged_message_gets_the_nudge_in_the_same_turn(self):
        s = Session(self.project)
        s.start()
        ctx = s.say(REMARK).context()
        self.assertIn("nsit add", ctx)
        self.assertIn("nsit skip", ctx)  # the silent way out when it was a false alarm

    def test_an_ordinary_message_gets_nothing(self):
        s = Session(self.project)
        s.start()
        self.assertEqual(s.say(ORDINARY).out, "")

    def test_the_nudge_comes_with_task_lessons(self):
        s = Session(self.project)
        s.start()
        s.say("keep refund notes short")
        s.add(lesson(rule="Refund notes state the 30 day window.", scope={"tasks": ["refund", "invoice"]}))
        s2 = Session(self.project)
        s2.start()
        ctx = s2.say("from now on write the refund note in French").context()
        self.assertIn("Refund notes state the 30 day window.", ctx)
        self.assertIn("nsit add", ctx)

    def test_the_turn_is_kept_with_its_flag(self):
        s = Session(self.project)
        s.start()
        s.say("until the redesign is merged leave src/pages alone")
        t = self.project.turn()
        self.assertEqual(t["prompt_id"], s.prompt_id)
        self.assertTrue(t["flagged"])
        self.assertTrue(t["confident"])  # a high-precision pattern ("until ..."), for the fallback in #5
        s.say("btw we name branches like feat/JIRA-123-slug. anyway, list the branches")
        t = self.project.turn()
        self.assertTrue(t["flagged"])
        self.assertFalse(t["confident"])
        s.say(ORDINARY)
        self.assertFalse(self.project.turn()["flagged"])


class StopSendBack(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()

    def test_blocks_once_when_nothing_was_recorded(self):
        self.s.say(REMARK)
        reason = blocked(self.s.stop())
        self.assertIn("nsit add", reason)
        self.assertIn("nsit skip", reason)
        self.assertEqual(self.s.stop(active=True).out, "")

    def test_never_blocks_a_second_time_in_the_same_turn(self):
        self.s.say(REMARK)
        self.assertIsNotNone(blocked(self.s.stop()))
        self.assertEqual(self.s.stop().out, "")  # even if Claude Code did not say stop_hook_active

    def test_an_unflagged_turn_is_left_alone(self):
        self.s.say(ORDINARY)
        self.assertEqual(self.s.stop().out, "")

    def test_nsit_add_in_the_turn_means_no_block(self):
        self.s.say(REMARK)
        r = self.s.add(lesson(rule="Use pnpm, never npm.", scope={"commands": ["^npm "]}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.s.stop().out, "")

    def test_a_refused_add_does_not_count(self):
        self.s.say(REMARK)
        self.assertEqual(self.s.add({"rule": "no why, no scope"}).code, 2)
        self.assertIsNotNone(blocked(self.s.stop()))

    def test_nsit_skip_in_the_turn_means_no_block_and_no_draft(self):
        self.s.say(REMARK)
        r = self.s.p.nsit("skip", "--reason", "one-off request for this task")
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))  # silent
        self.assertEqual(self.s.stop().out, "")
        self.assertEqual(self.project.draft_files(), [])

    def test_skip_is_auto_approved(self):
        self.s.say(REMARK)
        r = self.s.pre_bash("nsit skip --reason one-off-request")
        self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_a_stop_for_another_prompt_is_not_this_turns(self):
        self.s.say(REMARK)
        self.s.prompt_id = "some-other-prompt"
        self.assertEqual(self.s.stop().out, "")

    def test_skip_without_a_reason_says_how(self):
        r = self.project.nsit("skip")
        self.assertEqual(r.code, 2)
        self.assertIn("--reason", r.err)


class Drafts(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()

    def flagged_and_ignored(self, prompt=REMARK):
        self.s.say(prompt)
        self.s.stop()
        self.s.stop(active=True)

    def test_a_remark_still_unrecorded_after_the_send_back_becomes_a_draft(self):
        self.flagged_and_ignored()
        files = self.project.draft_files()
        self.assertEqual(len(files), 1)
        text = files[0].read_text()
        self.assertIn(REMARK, text)  # the exact words
        self.assertIn(self.s.id, text)
        self.assertTrue(self.project.git_ignored(".claude/nsit/drafts/" + files[0].name))

    def test_the_draft_is_shown_at_the_next_session_start_and_can_be_discarded(self):
        self.flagged_and_ignored()
        ctx = Session(self.project).start().context()
        self.assertIn("D-0001", ctx)
        self.assertIn(REMARK[:40], ctx)
        self.assertIn("nsit discard", ctx)
        r = self.project.nsit("discard", "D-0001")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.draft_files(), [])
        self.assertNotIn("D-0001", Session(self.project).start().context())

    def test_discarding_a_draft_that_is_not_there_says_so(self):
        r = self.project.nsit("discard", "D-0042")
        self.assertEqual(r.code, 2)
        self.assertIn("D-0042", r.err)

    def test_completing_a_draft_with_add_removes_it(self):
        self.flagged_and_ignored()
        s2 = Session(self.project)
        s2.start()
        r = s2.add({**lesson(rule="Use pnpm, never npm.", scope={"commands": ["^npm "]}), "from_draft": "D-0001"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.draft_files(), [])
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_adding_from_a_draft_that_is_not_there_is_refused(self):
        r = self.s.add({**lesson(), "from_draft": "D-0042"})
        self.assertEqual(r.code, 2)
        self.assertIn("D-0042", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_draft_is_made_once_per_remark(self):
        self.flagged_and_ignored()
        self.s.pre_compact()
        Session(self.project).start()
        self.assertEqual(len(self.project.draft_files()), 1)

    def test_a_remark_is_not_lost_when_the_next_message_arrives_before_stop(self):
        self.s.say(REMARK)  # the person interrupted: no Stop ran
        self.s.say(ORDINARY)
        self.assertEqual(len(self.project.draft_files()), 1)
        self.assertIn(REMARK, self.project.draft_files()[0].read_text())

    def test_a_remark_is_not_lost_when_the_session_ends_without_stop(self):
        self.s.say(REMARK)
        Session(self.project).start()
        self.assertEqual(len(self.project.draft_files()), 1)

    def test_a_draft_holds_no_secret(self):
        key = "sk-" + "ant-" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"
        self.flagged_and_ignored(f"from now on use {key} for the staging api")
        text = self.project.draft_files()[0].read_text()
        self.assertNotIn("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", text)
        self.assertIn("REDACTED", text)

    def test_a_pasted_private_key_is_not_kept_in_the_draft(self):
        self.flagged_and_ignored("from now on deploy with:\n-----BEGIN " + "RSA PRIVATE KEY-----\nAb3dE5gH7jK9mN1pQ3sT5vW7yZ")
        for f in self.project.draft_files():
            self.assertNotIn("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", f.read_text())

    def test_the_session_start_digest_shows_a_few_drafts_and_counts_the_rest(self):
        for i in range(5):
            self.flagged_and_ignored(f"from now on we use tool number {i} for builds")
        ctx = Session(self.project).start().context()
        self.assertEqual(ctx.count("[D-"), 3, ctx)
        self.assertIn("2 more", ctx)


class PreCompact(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()

    def test_saves_an_unrecorded_flagged_remark_and_tells_the_summary_to_keep_it(self):
        self.s.say(REMARK)
        r = self.s.pre_compact()
        self.assertEqual(r.code, 0)
        self.assertFalse(r.out.lstrip().startswith("{"), "PreCompact stdout is plain text, used as instructions")
        self.assertIn(REMARK, r.out)
        self.assertIn("nsit add", r.out)
        self.assertEqual(len(self.project.draft_files()), 1)

    def test_says_nothing_when_there_is_nothing_unrecorded(self):
        self.s.say(ORDINARY)
        self.assertEqual(self.s.pre_compact().out, "")
        self.s.say(REMARK)
        self.s.p.nsit("skip", "--reason", "one-off request")
        self.assertEqual(self.s.pre_compact().out, "")
        self.assertEqual(self.project.draft_files(), [])

    def test_the_draft_is_shown_when_the_session_restarts_after_compaction(self):
        self.s.say(REMARK)
        self.s.pre_compact()
        self.assertIn("D-0001", self.s.compact().context())


class MidTurnCompaction(PluginTest):
    """PreCompact can fall in the middle of a flagged turn: the draft it saves must not outlive what Claude does next."""

    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say(REMARK)
        self.s.pre_compact()

    def test_the_stop_after_it_does_not_send_claude_back_as_well(self):
        self.assertEqual(self.s.stop().out, "")

    def test_a_skip_afterwards_drops_the_draft(self):
        self.s.p.nsit("skip", "--reason", "one-off request")
        self.assertEqual(self.project.draft_files(), [])

    def test_recording_the_lesson_afterwards_drops_the_draft(self):
        self.assertEqual(self.s.add(lesson()).code, 0)
        self.assertEqual(self.project.draft_files(), [])

    def test_a_second_compaction_still_tells_the_summary_to_keep_it(self):
        self.assertIn(REMARK, self.s.pre_compact().out)

    def test_completing_an_old_draft_does_not_settle_the_flagged_remark(self):
        Session(self.project).start()  # keeps nothing: the draft above is the only one
        s2 = Session(self.project)
        s2.start()
        s2.say(REMARK + " again")
        self.assertEqual(s2.add({**lesson(), "from_draft": "D-0001"}).code, 0)
        self.assertIsNotNone(blocked(s2.stop()))


class SkipReason(PluginTest):
    def test_a_secret_in_the_reason_is_redacted_in_the_log(self):
        s = Session(self.project)
        s.start()
        s.say(REMARK)
        key = "sk-" + "ant-" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"
        self.assertEqual(s.p.nsit("skip", "--reason", f"it was about {key}").code, 0)
        text = (self.project.store / "log.jsonl").read_text()
        self.assertNotIn("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", text)
        self.assertIn("REDACTED", text)


class Corpora(unittest.TestCase):
    """The prototype's three wording corpora, through the UserPromptSubmit hook. Floors sit a little under what
    the patterns scored when this was written (see each row); the last corpus was never used to tune them
    before v2, so it is the honest one. A floor that fails means the patterns got worse, not that the corpus moved."""
    #            recall floor, precision floor   (measured: recall / precision)
    FLOORS = {"corpus_dev": (0.95, 0.95),        # 98% / 98%
              "corpus_heldout": (0.95, 0.88),    # 100% / 92%
              "corpus_heldout2": (0.74, 0.80)}   # 78% / 84%
    CONFIDENT_PRECISION = 0.95  # the high-precision subset, on all corpora together

    @classmethod
    def setUpClass(cls):
        cls.results = {}
        cls.confident_hits = [0, 0]  # true positives, false alarms of the high-precision subset
        for name in cls.FLOORS:
            corpus = json.loads((CORPORA / f"{name}.json").read_text())
            cls.results[name] = {kind: cls.through_hook(corpus[kind]) for kind in ("lesson", "ordinary")}
        for name in cls.FLOORS:
            cls.confident_hits[0] += sum(1 for _, c in cls.results[name]["lesson"] if c)
            cls.confident_hits[1] += sum(1 for _, c in cls.results[name]["ordinary"] if c)

    @classmethod
    def through_hook(cls, messages, workers=8):
        """[(flagged, confident)] per message, in order. One scratch project per worker thread."""
        def work(chunk):
            case = unittest.TestCase()
            p = Project.make(case)
            s = Session(p)
            out = []
            for m in chunk:
                s.say(m)
                t = p.turn()
                out.append((t["flagged"], t["confident"]))
            case.doCleanups()
            return out

        chunks = [messages[i::workers] for i in range(workers)]
        with ThreadPoolExecutor(workers) as pool:
            parts = list(pool.map(work, chunks))
        merged = [None] * len(messages)
        for i, part in enumerate(parts):
            merged[i::workers] = part
        return merged

    def test_recall_and_precision_floors(self):
        for name, (recall_floor, precision_floor) in self.FLOORS.items():
            with self.subTest(corpus=name):
                lessons, ordinary = self.results[name]["lesson"], self.results[name]["ordinary"]
                tp = sum(1 for f, _ in lessons if f)
                fp = sum(1 for f, _ in ordinary if f)
                recall, precision = tp / len(lessons), tp / (tp + fp)
                self.assertGreaterEqual(recall, recall_floor, f"{name}: recall {recall:.0%}")
                self.assertGreaterEqual(precision, precision_floor, f"{name}: precision {precision:.0%}")

    def test_the_high_precision_subset_is_nearly_always_right(self):
        tp, fp = self.confident_hits
        self.assertGreater(tp, 20)
        self.assertGreaterEqual(tp / (tp + fp), self.CONFIDENT_PRECISION)


if __name__ == "__main__":
    unittest.main()
