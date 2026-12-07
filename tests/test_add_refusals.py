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

    def add(self, **over):
        return self.project.nsit("add", stdin=json.dumps(lesson(**over)))

    # --- size limits (#37): what is kept, and what is injected later, stays small --------------------

    def test_a_rule_over_300_characters_is_refused_and_says_what_to_do(self):
        self.assert_refused(self.add(rule="x" * 412), "rule is 412 characters", "limit is 300", "one sentence")

    def test_a_why_over_600_characters_is_refused_and_says_what_to_do(self):
        self.assert_refused(self.add(why="y" * 740), "why is 740 characters", "limit is 600", "one reason")

    def test_a_rule_and_a_why_exactly_at_the_limits_are_kept(self):
        r = self.add(rule="x" * 300, why="y" * 600)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_the_length_counts_what_is_kept_not_the_spaces_that_are_squeezed_away(self):
        r = self.add(rule="Keep money   as integer\ncents. " + " " * 400)
        self.assertEqual(r.code, 0, r)

    def test_more_than_20_paths_are_refused_and_20_are_kept(self):
        self.assert_refused(self.add(scope={"paths": [f"src/m{i}/**" for i in range(21)]}),
                            "scope.paths has 21 entries", "limit is 20")
        r = self.add(scope={"paths": [f"src/m{i}/**" for i in range(20)]})
        self.assertEqual(r.code, 0, r)

    def test_more_than_10_command_patterns_are_refused(self):
        self.assert_refused(self.add(scope={"commands": [rf"\bcmd{i}\b" for i in range(11)]}),
                            "scope.commands has 11 entries", "limit is 10")

    def test_more_than_20_anchors_are_refused(self):
        self.assert_refused(self.add(anchors=[f"src/a{i}.js" for i in range(21)]),
                            "anchors has 21 entries", "limit is 20")

    def test_one_entry_over_200_characters_is_refused(self):
        self.assert_refused(self.add(scope={"paths": ["src/" + "d/" * 120 + "**"]}),
                            "an entry of scope.paths is", "limit is 200")
        self.assert_refused(self.add(scope={"commands": [r"\b" + "a" * 250 + r"\b"]}),
                            "an entry of scope.commands is", "limit is 200")
        self.assert_refused(self.add(anchors=["src/" + "a" * 250]), "an entry of anchors is", "limit is 200")

    def test_a_long_end_condition_of_any_kind_is_refused(self):
        self.assert_refused(self.add(until={"kind": "branch_merged", "branch": "a" * 300}),
                            "until.branch is 300", "limit is 200")
        self.assert_refused(self.add(until={"kind": "path_exists", "path": "a" * 300}),
                            "until.path is 300", "limit is 200")

    def test_a_long_source_by_is_refused(self):
        self.assert_refused(self.add(source={"by": "u" * 100, "words": "keep money as integer cents"}),
                            "source.by is 100", "limit is 40")

    def test_every_field_over_its_limit_is_named_at_once(self):
        self.assert_refused(self.add(rule="x" * 400, why="y" * 700, until="z" * 250, target="t" * 90),
                            "rule is 400", "why is 700", "until.text is 250", "target is 90")


if __name__ == "__main__":
    unittest.main()
