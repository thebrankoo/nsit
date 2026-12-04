"""`nsit add` refuses an incomplete lesson, says what is missing, and writes nothing."""
import json
import unittest

from harness import PluginTest, Session, lesson


class AddRefusals(PluginTest):
    def setUp(self):
        super().setUp()
        s = Session(self.project)
        s.start()
        s.say("keep money as integer cents")

    def assert_refused(self, result, *mentions):
        self.assertNotEqual(result.code, 0, result)
        for m in mentions:
            self.assertIn(m, result.err)
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(self.project.log(), [])

    def without(self, key):
        data = lesson()
        del data[key]
        return self.project.nsit("add", stdin=json.dumps(data))

    def test_missing_rule(self):
        self.assert_refused(self.without("rule"), "missing rule")

    def test_missing_why(self):
        self.assert_refused(self.without("why"), "missing why")

    def test_missing_source(self):
        self.assert_refused(self.without("source"), "missing source")

    def test_missing_scope(self):
        self.assert_refused(self.without("scope"), "missing scope", '{"always": true}')

    def test_empty_scope_is_not_always_on_by_accident(self):
        r = self.project.nsit("add", stdin=json.dumps(lesson(scope={"paths": []})))
        self.assert_refused(r, "empty scope")

    def test_every_missing_part_is_named_at_once(self):
        r = self.project.nsit("add", stdin=json.dumps({"rule": "Use pnpm."}))
        self.assert_refused(r, "missing why", "missing source", "missing scope")

    def test_blank_strings_count_as_missing(self):
        r = self.project.nsit("add", stdin=json.dumps(lesson(why="   ")))
        self.assert_refused(r, "missing why")

    def test_not_json(self):
        self.assert_refused(self.project.nsit("add", stdin="rule: use pnpm"), "not valid JSON")

    def test_no_stdin_shows_the_form(self):
        self.assert_refused(self.project.nsit("add"), "nsit add <<'EOF'")


if __name__ == "__main__":
    unittest.main()
