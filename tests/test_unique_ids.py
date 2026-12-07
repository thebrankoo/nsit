"""Issue #38: two lessons never share an id. A duplicate (two merged branches that each recorded L-0002, two
`nsit add` runs at the same moment, a lesson file copied by hand) is renumbered: the lesson with the earlier
`source.time` keeps the id (ties: the file name), the other gets the next free id. Archived lessons count."""
import json
import re
import subprocess
import unittest

from harness import CLI, FIXED_NOW, PluginTest, Session, lesson

EARLY, LATE = "2026-12-01T09:00:00Z", "2026-12-02T09:00:00Z"


class UniqueIds(PluginTest):
    def record(self, rule, when=FIXED_NOW, *flags, **over):
        r = self.project.nsit("add", *(flags or ("--distinct",)), stdin=json.dumps(lesson(rule=rule, why=rule, **over)),
                              env={"NSIT_NOW": when})
        self.assertEqual(r.code, 0, r)
        return r

    def file_of(self, lesson_id, folder=None):
        folder = folder or self.project.store / "lessons"
        return next(f for f in folder.glob("*.md") if f.name.startswith(lesson_id + "-"))

    def copy_as(self, lesson_id, new_id, rule, when):
        """A lesson file made by hand: an existing one copied, given another rule, time and id."""
        src = self.file_of(lesson_id)
        text = src.read_text().replace(f'"{lesson_id}"', f'"{new_id}"')
        text = re.sub(r'^rule: .*$', f"rule: {json.dumps(rule)}", text, count=1, flags=re.M)
        text = re.sub(r'"time": "[^"]*"', f'"time": "{when}"', text, count=1)
        dest = src.with_name(f"{new_id}-{rule.lower().replace(' ', '-').strip('.')}.md")
        dest.write_text(text)
        return dest

    def ids(self):
        return sorted(self.project.field(f.name[:6], "id") for f in self.project.lesson_files())

    def by_rule(self, rule):
        return next(f for f in self.project.lesson_files() if f'rule: "{rule}"' in f.read_text())

    def snapshot(self):
        return {f: f.read_bytes() for f in sorted(self.project.store.rglob("*.md"))}

    def renumbers(self):
        return [e for e in self.project.log() if e.get("action") == "renumber"]

    def test_the_later_lesson_by_source_time_is_renumbered(self):
        self.record("Rule one.", LATE)
        self.record("Rule two.", EARLY)
        self.file_of("L-0002").unlink()
        self.copy_as("L-0001", "L-0001", "Rule two.", EARLY)  # same id, earlier time
        Session(self.project).start()
        self.assertEqual(self.ids(), ["L-0001", "L-0002"])
        self.assertTrue(self.by_rule("Rule two.").name.startswith("L-0001-"))
        later = self.by_rule("Rule one.")
        self.assertTrue(later.name.startswith("L-0002-"), later.name)
        self.assertIn('id: "L-0002"', later.read_text())

    def test_equal_times_the_file_name_decides(self):
        self.record("Rule one.")
        self.copy_as("L-0001", "L-0001", "Another rule.", FIXED_NOW)  # L-0001-another-rule.md sorts first
        Session(self.project).start()
        self.assertTrue(self.by_rule("Another rule.").name.startswith("L-0001-"))
        self.assertTrue(self.by_rule("Rule one.").name.startswith("L-0002-rule-one"))

    def test_an_archived_and_an_active_lesson_with_one_id_are_a_duplicate(self):
        self.record("Rule one.", EARLY)
        self.assertEqual(self.project.nsit("end", "L-0001", "--because", "done").code, 0)
        archived = self.file_of("L-0001", self.project.store / "lessons" / "archive")
        before = archived.read_bytes()
        self.record("Rule two.", LATE)
        f = self.file_of("L-0002")
        f.write_text(f.read_text().replace('"L-0002"', '"L-0001"'))
        f.rename(f.with_name(f.name.replace("L-0002", "L-0001")))
        Session(self.project).start()
        self.assertEqual(self.ids(), ["L-0002"])
        self.assertEqual(archived.read_bytes(), before)

    def test_running_session_start_twice_changes_nothing_the_second_time(self):
        self.record("Rule one.", LATE)
        self.copy_as("L-0001", "L-0001", "Rule two.", EARLY)
        first = Session(self.project).start()
        after = self.snapshot()
        log = self.project.log()
        second = Session(self.project).start()
        self.assertEqual(self.snapshot(), after)
        self.assertEqual(self.renumbers(), [e for e in log if e.get("action") == "renumber"])
        self.assertIn("is now L-0002", first.context())
        self.assertIn("is now L-0002", first.json()["systemMessage"])
        self.assertIn("commit", first.json()["systemMessage"].lower())
        self.assertNotIn("is now", second.context() or "")

    def test_the_renumber_is_logged_and_earlier_log_lines_stay(self):
        self.record("Rule one.", LATE)
        self.copy_as("L-0001", "L-0001", "Rule two.", EARLY)
        before = (self.project.store / "log.jsonl").read_text()
        Session(self.project).start()
        after = (self.project.store / "log.jsonl").read_text()
        self.assertTrue(after.startswith(before))
        (entry,) = self.renumbers()
        self.assertEqual((entry["id"], entry["to"]), ("L-0001", "L-0002"))
        self.assertTrue(entry["file"].startswith("L-0002-rule-one"), entry)

    def test_a_link_both_sides_agree_on_follows_the_renumber(self):
        self.record("Use pnpm.", EARLY)
        self.record("Use npm.", LATE, "--supersedes", "L-0001")  # L-0002 supersedes L-0001
        hand = self.copy_as("L-0002", "L-0002", "Hand copy.", EARLY)  # earlier: keeps L-0002, "Use npm." moves on
        hand.write_text(hand.read_text().replace('supersedes: ["L-0001"]', "supersedes: null"))  # it does not agree
        Session(self.project).start()
        npm = self.by_rule("Use npm.")
        self.assertTrue(npm.name.startswith("L-0003-"), npm.name)
        archived = self.file_of("L-0001", self.project.store / "lessons" / "archive")
        self.assertIn('superseded_by: "L-0003"', archived.read_text())
        self.assertIn("superseded by L-0003", self.project.nsit("list").out)

    def test_an_ambiguous_link_is_left_alone(self):
        self.record("Use pnpm.", EARLY)
        self.record("Use npm.", LATE, "--supersedes", "L-0001")
        self.copy_as("L-0002", "L-0002", "Hand copy.", EARLY)  # it too says it supersedes L-0001
        Session(self.project).start()
        archived = self.file_of("L-0001", self.project.store / "lessons" / "archive")
        self.assertIn('superseded_by: "L-0002"', archived.read_text())

    def test_nsit_list_warns_about_a_duplicate_and_changes_no_file(self):
        self.record("Rule one.")
        self.copy_as("L-0001", "L-0001", "Rule two.", EARLY)
        before = self.snapshot()
        out = self.project.nsit("list").out
        self.assertIn("Duplicate", out)
        self.assertIn("L-0001", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.renumbers(), [])

    def test_two_nsit_add_runs_at_the_same_moment_get_different_ids(self):
        env = self.project.env()
        procs = [subprocess.Popen([str(CLI), "add", "--distinct"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, cwd=self.project.root, env=env)
                 for _ in range(6)]
        for n, p in enumerate(procs):
            p.stdin.write(json.dumps(lesson(rule=f"Parallel rule {n}.", why=f"w{n}",
                                            scope={"paths": [f"dir{n}/**"]})))
            p.stdin.close()
        for p in procs:
            self.assertEqual(p.wait(timeout=30), 0, p.stderr.read())
        ids = [self.project.field(f.name[:6], "id") for f in self.project.lesson_files()]
        self.assertEqual(len(ids), 6)
        self.assertEqual(len(set(ids)), 6, ids)


class MergedStore(PluginTest):
    """The merge of two branches that each recorded L-0002 (as in test_edge_cases.MergedBranches)."""

    GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]

    def git(self, *args, cwd=None):
        r = subprocess.run(self.GIT + list(args), cwd=cwd or self.project.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout

    def add(self, rule, where="src/billing/**"):
        r = self.project.nsit("add", "--distinct", stdin=json.dumps(
            lesson(rule=rule, why=rule, scope={"paths": [where]})))
        self.assertEqual(r.code, 0, r)

    def setUp(self):
        super().setUp()
        trunk = self.git("rev-parse", "--abbrev-ref", "HEAD").strip()
        self.add("First lesson on the trunk.", "docs/**")
        self.git("add", "-A")
        self.git("commit", "-qm", "L-0001")
        self.git("checkout", "-q", "-b", "other")
        self.add("Billing on the other branch rounds half up.")
        self.git("add", "-A")
        self.git("commit", "-qm", "other")
        self.git("checkout", "-q", trunk)
        self.add("Billing on the trunk keeps integer cents.")
        self.git("add", "-A")
        self.git("commit", "-qm", "trunk")
        self.git("merge", "-q", "--no-edit", "other")

    def test_nsit_end_first_renumbers_then_ends_the_lesson_that_kept_the_id(self):
        r = self.project.nsit("end", "L-0002", "--because", "no longer needed")
        self.assertEqual(r.code, 0, r)
        self.assertIn("rounds half up", r.out.split("Ended")[1])  # "other" sorts before "trunk": it kept L-0002
        rest = [f.read_text() for f in self.project.lesson_files()]
        self.assertTrue(any("integer cents" in t and '"L-0003"' in t for t in rest), rest)
        actions = [e["action"] for e in self.project.log()]
        self.assertLess(actions.index("renumber"), actions.index("end"))

    def test_nsit_add_supersedes_first_renumbers_then_replaces_the_lesson_that_kept_the_id(self):
        r = self.project.nsit("add", "--supersedes", "L-0002", stdin=json.dumps(
            lesson(rule="Billing rounds half even.", why="new tax rule", scope={"paths": ["src/billing/**"]})))
        self.assertEqual(r.code, 0, r)
        self.assertIn("is now L-0003", r.out)
        self.assertIn("Superseded L-0002", r.out)
        (archived,) = (self.project.store / "lessons" / "archive").glob("*.md")
        self.assertIn("rounds half up", archived.read_text())  # the one that kept L-0002
        self.assertTrue(any("integer cents" in f.read_text() and f.name.startswith("L-0003-")
                            for f in self.project.lesson_files()))

    def test_two_clones_renumber_the_same_way_and_their_commits_merge_cleanly(self):
        clone = self.project.root.parent / "clone"
        subprocess.run(["git", "clone", "-q", str(self.project.root), str(clone)], check=True)
        Session(self.project).start()
        from harness import Project
        Session(Project(clone)).start()
        for where in (self.project.root, clone):
            self.git("add", "-A", cwd=where)
            self.git("commit", "-qm", "renumber", cwd=where)
        self.git("pull", "-q", "--no-rebase", "--no-edit", str(clone), "HEAD")
        names = sorted(f.name for f in self.project.lesson_files())
        self.assertEqual(names, sorted(f.name for f in (clone / ".claude/nsit/lessons").glob("*.md")))
        self.assertEqual([n[:6] for n in names], ["L-0001", "L-0002", "L-0003"])


if __name__ == "__main__":
    unittest.main()
