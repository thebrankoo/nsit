"""GH-78 (ADR 0013): learned paths. A task lesson keeps the files Claude edited while it applied, in the gitignored
`.claude/nsit/learned.json`, and comes up again on those files. These tests reach the library in-process."""
import json
import sys
import unittest
from unittest import mock

from harness import PLUGIN, PluginTest

sys.path.insert(0, str(PLUGIN / "lib"))

from nsit import learned  # noqa: E402
from nsit.store import Store  # noqa: E402

RULE = "use the cli module's --verbose flag"


def fm(lid="L-0003", rule=RULE):
    return {"id": lid, "rule": rule}


class LearnedStore(PluginTest):
    def setUp(self):
        super().setUp()
        self.store = Store(self.project.root)
        self.file = self.store.dir / learned.FILE

    def record(self, rel, lessons=None):
        learned.record(self.store, [fm()] if lessons is None else lessons, rel)

    def learned(self):
        return learned.all_learned(self.store)

    def test_record_then_all_learned_round_trips(self):
        self.record("src/cli.py")
        self.assertEqual(self.learned(), {"L-0003": {"rule": RULE, "paths": ["src/cli.py"]}})

    def test_newest_first_and_duplicates_collapse(self):
        for rel in ["a.py", "b.py", "a.py", "c.py"]:
            self.record(rel)
        self.assertEqual(self.learned()["L-0003"]["paths"], ["c.py", "a.py", "b.py"])

    def test_paths_are_capped_at_PATHS_MAX_dropping_the_oldest(self):
        self.assertEqual(learned.PATHS_MAX, 20)
        for i in range(25):
            self.record(f"p{i}.py")
        paths = self.learned()["L-0003"]["paths"]
        self.assertEqual(len(paths), 20)
        self.assertEqual(paths[0], "p24.py")
        self.assertEqual(paths[-1], "p5.py")
        self.assertNotIn("p4.py", paths)

    def test_one_record_covers_every_lesson_in_the_list(self):
        self.record("x.py", [fm("L-0001", "r1"), fm("L-0002", "r2")])
        self.assertEqual(self.learned(), {"L-0001": {"rule": "r1", "paths": ["x.py"]},
                                          "L-0002": {"rule": "r2", "paths": ["x.py"]}})

    def test_a_changed_rule_resets_the_entry(self):
        self.record("old.py")
        self.record("new.py", [fm(rule="a reworded rule")])
        self.assertEqual(self.learned(), {"L-0003": {"rule": "a reworded rule", "paths": ["new.py"]}})
        self.assertFalse(learned.applies(self.learned(), fm(), "old.py"))
        self.assertFalse(learned.applies(self.learned(), fm(), "new.py"))
        self.assertTrue(learned.applies(self.learned(), fm(rule="a reworded rule"), "new.py"))

    def test_applies_to_a_file_only_on_exact_match(self):
        self.record("src/cli.py")
        known = self.learned()
        self.assertTrue(learned.applies(known, fm(), "src/cli.py"))
        self.assertFalse(learned.applies(known, fm(), "src/cli.py.bak"))
        self.assertFalse(learned.applies(known, fm(), "src"))
        self.assertFalse(learned.applies(known, fm(), "cli.py"))
        self.assertFalse(learned.applies(known, fm(), None))

    def test_applies_to_a_folder_only_for_the_files_own_parent(self):
        self.record("src/cli.py")
        known = self.learned()
        self.assertTrue(learned.applies(known, fm(), "src", folder=True))
        self.assertFalse(learned.applies(known, fm(), "", folder=True))
        self.assertFalse(learned.applies(known, fm(), ".", folder=True))
        self.assertFalse(learned.applies(known, fm(), "lib", folder=True))
        self.assertFalse(learned.applies(known, fm(), "src/cli.py", folder=True))

    def test_applies_needs_an_entry_with_the_same_rule(self):
        self.record("src/cli.py")
        self.assertFalse(learned.applies(self.learned(), fm("L-0009"), "src/cli.py"))
        self.assertFalse(learned.applies(self.learned(), fm(rule="other"), "src/cli.py"))
        self.assertFalse(learned.applies({}, fm(), "src/cli.py"))

    def test_a_path_inside_the_store_is_not_kept(self):
        self.record(".claude/nsit/learned.json")
        self.record(".claude/nsit/lessons/L-0003-x.md")
        self.record(".claude/nsit")
        self.assertFalse(self.file.exists())
        self.assertEqual(self.learned(), {})

    def test_nothing_is_written_for_an_empty_or_non_string_path_or_no_lesson(self):
        self.record("")
        self.record(None)
        self.record(3)
        self.record("src/cli.py", [])
        self.assertFalse(self.file.exists())

    def test_an_unreadable_file_reads_as_empty_and_record_does_not_raise(self):
        self.store.ensure()
        self.file.write_text("{ not json")
        self.assertEqual(self.learned(), {})
        self.record("src/cli.py")  # must not raise
        self.assertEqual(self.learned(), {"L-0003": {"rule": RULE, "paths": ["src/cli.py"]}})

    def test_a_file_that_is_not_an_object_reads_as_empty(self):
        self.store.ensure()
        self.file.write_text("[1, 2]")
        self.assertEqual(self.learned(), {})

    def test_malformed_entries_are_skipped(self):
        self.store.ensure()
        self.file.write_text(json.dumps({
            "L-1": {"rule": "r", "paths": "not a list"},
            "L-2": {"paths": ["a.py"]},
            "L-3": {"rule": "r", "paths": [1, 2]},
            "L-4": "nope",
            "L-5": {"rule": "r", "paths": ["ok.py"]},
        }))
        self.assertEqual(self.learned(), {"L-5": {"rule": "r", "paths": ["ok.py"]}})

    def test_at_most_LESSONS_MAX_lessons_dropping_the_least_recently_learned(self):
        self.assertEqual(learned.LESSONS_MAX, 200)
        times = iter(f"2026-12-05T10:{i // 60:02d}:{i % 60:02d}Z" for i in range(201))
        with mock.patch("nsit.learned.now", side_effect=lambda: next(times)):
            for i in range(1, 202):
                learned.record(self.store, [fm(f"L-{i:04d}", "r")], "x.py")
        known = self.learned()
        self.assertEqual(len(known), 200)
        self.assertNotIn("L-0001", known)
        self.assertIn("L-0201", known)

    def test_after_ensure_the_file_is_gitignored(self):
        self.store.ensure()
        self.assertTrue(self.project.git_ignored(".claude/nsit/learned.json"))
        self.assertTrue(self.project.git_ignored(".claude/nsit/learned.lock"))
        self.assertIn("learned.json", (self.store.dir / ".gitignore").read_text().split())


if __name__ == "__main__":
    unittest.main()
