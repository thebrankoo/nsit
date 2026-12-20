"""A person who gives no reason for a lesson: Claude sends "why": "not stated", it is recorded, and every place
the lesson is shown says "no reason given" instead of a reason. A missing or blank why is still refused."""
import json
import unittest

from harness import PluginTest, Session, lesson

BILLING = lesson(rule="Billing code keeps money as integer cents.", scope={"paths": ["src/billing/**"]})
CENTS_LINE = "- [L-0001] Keep money amounts as integer cents. (no reason given)"


class NotStatedWhy(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("keep money as integer cents")

    def add(self, *flags, **over):
        return self.s.add(lesson(**over), *flags)

    def lesson_text(self):
        files = self.project.lesson_files()
        self.assertEqual(len(files), 1, files)
        return files[0].read_text()

    def assert_refused(self, result, *mentions):
        self.assertNotEqual(result.code, 0, result)
        for m in mentions:
            self.assertIn(m, result.err)
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(self.project.log(), [])

    # --- recorded, and canonicalised -------------------------------------------------------------------

    def test_not_stated_is_recorded_as_the_why(self):
        r = self.add(why="not stated")
        self.assertEqual(r.code, 0, r)
        self.assertIn('\nwhy: "not stated"\n', self.lesson_text())

    def test_not_stated_with_a_period_or_capitals_is_stored_as_not_stated(self):
        for i, why in enumerate(["Not stated.", "NOT STATED", "not stated."], start=1):
            with self.subTest(why=why):
                r = self.add("--distinct", rule=f"Keep money amounts as integer cents, rule {i}.", why=why)
                self.assertEqual(r.code, 0, r)
                text = self.project.lesson_files()[-1].read_text()
                self.assertIn('\nwhy: "not stated"\n', text)

    def test_a_real_reason_is_stored_as_given(self):
        r = self.add()
        self.assertEqual(r.code, 0, r)
        self.assertIn('\nwhy: "Float rounding put wrong totals on invoices."\n', self.lesson_text())

    # --- still refused without a why -----------------------------------------------------------------

    def test_missing_why_is_still_refused_and_names_the_alternative(self):
        data = lesson()
        del data["why"]
        r = self.project.nsit("add", stdin=json.dumps(data))
        self.assert_refused(r, "missing why", "not stated")

    def test_blank_why_is_still_refused_and_names_the_alternative(self):
        r = self.add(why="   ")
        self.assert_refused(r, "missing why", "not stated")

    # --- where the lesson is shown -------------------------------------------------------------------

    def test_session_start_shows_no_reason_given_and_no_why(self):
        self.add(why="not stated")
        ctx = Session(self.project).start().context()
        lines = [l for l in ctx.splitlines() if "Keep money amounts as integer cents." in l]
        self.assertEqual(lines, [CENTS_LINE], ctx)
        self.assertNotIn("Why:", ctx)

    def test_a_real_reason_still_shows_as_why(self):
        self.add()
        ctx = Session(self.project).start().context()
        self.assertIn("- [L-0001] Keep money amounts as integer cents. Why: "
                      "Float rounding put wrong totals on invoices.", ctx)

    def test_a_hand_edited_not_stated_still_shows_no_reason_given(self):
        self.add(why="not stated")
        f = self.project.lesson_files()[0]
        f.write_text(f.read_text().replace('why: "not stated"', 'why: "Not stated."'))
        ctx = Session(self.project).start().context()
        self.assertIn(CENTS_LINE, ctx)
        self.assertNotIn("Why:", ctx)

    def test_a_path_scoped_injection_shows_no_reason_given_and_no_why(self):
        r = self.s.add(lesson(rule=BILLING["rule"], why="not stated", scope=BILLING["scope"]))
        self.assertEqual(r.code, 0, r)
        ctx = self.s.read("src/billing/fees.js").context()
        self.assertIn("- [L-0001] Billing code keeps money as integer cents. (no reason given)", ctx, ctx)
        self.assertNotIn("Why:", ctx)

    def test_the_lesson_body_says_the_person_gave_no_reason(self):
        self.add(why="not stated")
        text = self.lesson_text()
        self.assertIn("## Why\n\nNot stated: the person gave no reason.\n", text)

    def test_nsit_list_shows_no_reason_and_no_invented_one(self):
        self.add(why="not stated")
        out = self.project.nsit("list").out
        self.assertIn("Keep money amounts as integer cents.", out)
        self.assertNotIn("Why:", out)
        self.assertNotIn("not stated", out.lower())


if __name__ == "__main__":
    unittest.main()
