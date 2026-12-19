"""Issue #11: a new lesson replaces an outdated one instead of contradicting it, and there are no duplicates.

`nsit add` searches the active lessons. When a conflict is possible it refuses and lists the candidates, and
Claude runs it again with `--supersedes <id>`, `--update <id>` or `--distinct`."""
import json
import unittest

from harness import PluginTest, Session, lesson, split_listing

INSTALL = {"tasks": ["install", "dependencies"]}
PNPM = dict(rule="Use pnpm to install packages.", why="npm rewrites the lockfile.", scope=INSTALL,
            source={"by": "user", "words": "we use pnpm here"})
NPM = dict(rule="Use npm to install packages.", why="We moved off pnpm.", scope=INSTALL,
           source={"by": "user", "words": "we use npm here"})


class Conflicts(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("we use pnpm here, npm rewrites the lockfile")

    def add(self, data, *flags):
        return self.project.nsit("add", *flags, stdin=json.dumps(data))

    def record(self, **over):
        r = self.add(lesson(**over))
        self.assertEqual(r.code, 0, r)
        return r

    def archived(self):
        d = self.project.store / "lessons" / "archive"
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def assert_refused(self, r, *mentions):
        self.assertEqual(r.code, 2, r)
        self.assertIn("nothing was recorded", r.err)
        for m in mentions:
            self.assertIn(m, r.err)

    # --- supersede ------------------------------------------------------------------------------

    def test_a_contradiction_in_the_same_scope_is_refused_and_the_old_lesson_listed(self):
        self.record(**PNPM)
        before = self.project.log()
        r = self.add(lesson(**NPM))
        self.assert_refused(r, "L-0001", "Use pnpm to install packages.",
                            "--supersedes L-0001", "--update L-0001", "--distinct")
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.assertEqual(self.project.log(), before)

    def test_supersedes_archives_the_old_lesson_and_links_it_from_the_new_one(self):
        self.record(**PNPM)
        r = self.add(lesson(**NPM), "--supersedes", "L-0001")
        self.assertEqual(r.code, 0, r)
        self.assertIn("L-0002", r.out)
        self.assertIn("L-0001", r.out)

        [new] = self.project.lesson_files()
        self.assertTrue(new.name.startswith("L-0002"))
        new_text = new.read_text()
        self.assertIn('supersedes: ["L-0001"]', new_text)
        self.assertIn("L-0001", new_text.split("## Where it came from")[1].split("## Where it applies")[0])

        [old] = self.archived()
        self.assertTrue(old.name.startswith("L-0001"))
        old_text = old.read_text()
        self.assertIn('status: "superseded"', old_text)
        self.assertIn('superseded_by: "L-0002"', old_text)
        self.assertIn("Use pnpm to install packages.", old_text)

    def test_a_superseded_lesson_is_never_shown_or_listed_again(self):
        self.record(**{**PNPM, "scope": {"always": True}})
        self.add(lesson(**{**NPM, "scope": {"always": True}}), "--supersedes", "L-0001")
        ctx = Session(self.project).start().context()
        self.assertIn("Use npm to install packages.", ctx)
        self.assertNotIn("Use pnpm", ctx)
        listing, ended = split_listing(self.project.nsit("list").out)
        self.assertIn("L-0002", listing)
        self.assertNotIn("L-0001", listing)
        self.assertIn("L-0001 Use pnpm to install packages. (superseded by L-0002)", ended)  # listed as ended (#32)

    def test_the_log_says_what_was_superseded(self):
        self.record(**PNPM)
        self.add(lesson(**NPM), "--supersedes", "L-0001")
        entries = self.project.log()
        self.assertEqual([e["action"] for e in entries], ["add", "add", "supersede"])
        self.assertEqual(entries[-1]["id"], "L-0001")
        self.assertEqual(entries[-1]["by"], "L-0002")

    def test_ids_are_not_reused_after_a_lesson_is_archived(self):
        self.record(**PNPM)
        self.add(lesson(**NPM), "--supersedes", "L-0001")
        self.record(rule="Keep money as integer cents.", scope={"paths": ["src/billing/**"]})
        self.assertEqual([f.name[:6] for f in self.project.lesson_files()], ["L-0002", "L-0003"])

    def test_one_new_lesson_can_replace_several(self):
        self.record(**PNPM)
        self.add(lesson(rule="Install with yarn.", why="old habit", scope=INSTALL), "--distinct")
        r = self.add(lesson(**NPM), "--supersedes", "L-0001", "--supersedes", "L-0002")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.archived()), 2)
        self.assertIn('supersedes: ["L-0001", "L-0002"]', self.project.lesson_files()[0].read_text())

    # --- update and duplicates ------------------------------------------------------------------

    def test_an_exact_duplicate_updates_the_existing_lesson(self):
        self.record(**PNPM)
        r = self.add(lesson(**PNPM))
        self.assertEqual(r.code, 0, r)
        self.assertIn("Updated L-0001", r.out)
        self.assertEqual(len(self.project.lesson_files()), 1)
        self.assertEqual(self.archived(), [])
        self.assertEqual(self.project.log()[-1]["action"], "update")

    def test_a_duplicate_differing_only_in_case_and_spacing_is_still_a_duplicate(self):
        self.record(**PNPM)
        r = self.add(lesson(**{**PNPM, "rule": "  use PNPM to install   packages "}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_the_same_rule_in_a_scope_that_overlaps_nothing_is_a_different_lesson(self):
        self.record(**PNPM)
        r = self.add(lesson(**{**PNPM, "scope": {"paths": ["web/**"]}}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 2)

    def test_update_rewrites_the_named_lesson_and_keeps_its_id_mode_and_violations(self):
        self.record(**PNPM)
        self.project.set_mode("L-0001", "gate")
        r = self.add(lesson(**{**PNPM, "rule": "Use pnpm, never npm, to install packages."}), "--update", "L-0001")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Updated L-0001", r.out)
        [f] = self.project.lesson_files()
        text = f.read_text()
        self.assertIn("Use pnpm, never npm, to install packages.", text)
        self.assertIn('mode: "gate"', text)
        self.assertIn("violations: 0", text)
        self.assertEqual(self.archived(), [])
        self.assertEqual(self.project.log()[-1]["action"], "update")

    def test_update_of_a_lesson_that_does_not_exist_is_refused(self):
        self.record(**PNPM)
        r = self.add(lesson(**NPM), "--update", "L-0009")
        self.assert_refused(r, "L-0009")
        self.assertEqual(len(self.project.lesson_files()), 1)

    # --- distinct and the checks that stay quiet ------------------------------------------------

    def test_distinct_keeps_both(self):
        self.record(**PNPM)
        r = self.add(lesson(rule="Run installs from the repo root.", why="workspaces", scope=INSTALL), "--distinct")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 2)
        self.assertEqual(self.archived(), [])

    def test_a_lesson_in_an_unrelated_scope_is_not_checked(self):
        self.record(**PNPM)
        r = self.add(lesson(rule="Keep money as integer cents.", why="floats", scope={"paths": ["src/billing/**"]}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 2)

    def test_the_same_words_in_a_disjoint_scope_are_not_a_conflict(self):
        self.record(**PNPM)
        r = self.add(lesson(**{**NPM, "scope": {"paths": ["legacy/**"]}}))
        self.assertEqual(r.code, 0, r)

    def test_lessons_that_are_not_active_are_not_candidates(self):
        self.record(**PNPM)
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace('status: "active"', 'status: "stale"'))
        r = self.add(lesson(**NPM))
        self.assertEqual(r.code, 0, r)

    # --- how a conflict is found ----------------------------------------------------------------

    def test_same_target_in_an_overlapping_scope_is_a_certain_conflict(self):
        self.record(rule="Never touch the lockfile by hand.", why="it is generated",
                    scope={"paths": ["pnpm-lock.yaml"]}, target="lockfile", polarity="forbid")
        r = self.add(lesson(rule="Edit pnpm-lock.yaml directly when merging.", why="conflicts are easier",
                            scope={"paths": ["*.yaml"]}, target="lockfile", polarity="require"))
        self.assert_refused(r, "L-0001", "certain conflict", "lockfile")

    def test_the_same_target_and_polarity_is_a_possible_duplicate_not_a_certain_conflict(self):
        self.record(rule="Never touch the lockfile by hand.", why="generated", scope={"paths": ["pnpm-lock.yaml"]},
                    target="lockfile", polarity="forbid")
        r = self.add(lesson(rule="The lockfile is generated: hands off.", why="CI regenerates it",
                            scope={"paths": ["pnpm-lock.yaml"]}, target="lockfile", polarity="forbid"))
        self.assert_refused(r, "L-0001", "possible duplicate")
        self.assertNotIn("certain", r.err)

    def test_distinct_cannot_keep_a_certain_contradiction(self):
        self.record(rule="Never touch the lockfile by hand.", why="generated", scope={"paths": ["pnpm-lock.yaml"]},
                    target="lockfile", polarity="forbid")
        r = self.add(lesson(rule="Edit the lockfile by hand when merging.", why="easier",
                            scope={"paths": ["pnpm-lock.yaml"]}, target="lockfile", polarity="require"),
                     "--distinct")
        self.assert_refused(r, "L-0001", "--supersedes L-0001")
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_distinct_on_an_exact_duplicate_still_updates_and_says_so(self):
        self.record(**PNPM)
        r = self.add(lesson(**PNPM), "--distinct")
        self.assertEqual(r.code, 0, r)
        self.assertIn("Updated L-0001", r.out)
        self.assertIn("--distinct was not applied", r.out)
        self.assertEqual(len(self.project.lesson_files()), 1)

    def test_the_same_target_in_a_disjoint_scope_is_not_a_conflict(self):
        self.record(rule="Never touch the lockfile by hand.", why="it is generated",
                    scope={"paths": ["web/pnpm-lock.yaml"]}, target="lockfile", polarity="forbid")
        r = self.add(lesson(rule="Edit the lockfile when merging.", why="easier", scope={"paths": ["api/**"]},
                            target="lockfile", polarity="require"))
        self.assertEqual(r.code, 0, r)

    def test_shared_words_in_overlapping_scopes_make_a_possible_conflict(self):
        self.record(rule="Run tests with make test.", why="the Makefile sets up the database.",
                    scope={"paths": ["src/**"]})
        r = self.add(lesson(rule="Run tests with npm test.", why="the Makefile is gone.",
                            scope={"paths": ["src/api/**"]}))
        self.assert_refused(r, "L-0001", "--supersedes L-0001")

    def test_a_word_and_its_ing_form_are_shared_words(self):
        self.record(rule="Lint code before commit.", why="the CI gate fails otherwise.", scope={"paths": ["src/**"]})
        r = self.add(lesson(rule="Linting code runs in CI.", why="the pipeline lints.",
                            scope={"paths": ["src/api/**"]}))
        self.assert_refused(r, "L-0001", "lint")

    def test_a_lesson_with_no_shared_words_in_a_different_but_overlapping_scope_is_not_flagged(self):
        self.record(rule="Run tests with make test.", why="database", scope={"paths": ["src/**"]})
        r = self.add(lesson(rule="Keep money as integer cents.", why="floats", scope={"paths": ["src/api/**"]}))
        self.assertEqual(r.code, 0, r)

    def test_a_root_anchored_name_and_the_bare_name_are_different_scopes_that_overlap(self):
        self.record(rule="Keep the scripts sorted.", why="diffs stay small", scope={"paths": ["/package.json"]})
        # no shared words: only the very same scope would make it a candidate
        r = self.add(lesson(rule="Pin every dependency.", why="reproducible builds", scope={"paths": ["package.json"]}))
        self.assertEqual(r.code, 0, r)
        # shared words: the scopes overlap, so it is a possible conflict
        r = self.add(lesson(rule="Keep the scripts unsorted.", why="grouped by task", scope={"paths": ["package.json"]}))
        self.assert_refused(r, "L-0001")

    def test_an_always_on_lesson_overlaps_every_scope(self):
        self.record(rule="Use pnpm to install packages.", why="lockfile", scope={"always": True},
                    target="package-manager", polarity="require")
        r = self.add(lesson(rule="Use npm in the legacy folder.", why="old", scope={"paths": ["legacy/**"]},
                            target="package-manager", polarity="require"))
        self.assert_refused(r, "L-0001")

    def test_at_most_five_candidates_are_listed(self):
        self.record(rule="Rule number 0 about thing0.", why="reason 0", scope=INSTALL)
        for i in range(1, 7):
            r = self.add(lesson(rule=f"Rule number {i} about thing{i}.", why=f"reason {i}", scope=INSTALL), "--distinct")
            self.assertEqual(r.code, 0, r)
        r = self.add(lesson(rule="Brand new unrelated words.", why="w", scope=INSTALL))
        self.assert_refused(r)
        self.assertEqual(r.err.count("\n  - L-"), 5, r.err)

    # --- rival tools (#74) ----------------------------------------------------------------------

    NPM_NOT_PNPM = dict(rule="Use npm, not pnpm, to install or add packages.", why="npm rewrites the lockfile.",
                        scope={"commands": ["^pnpm "], "tasks": ["dependencies", "install", "packages"]})

    def test_a_new_lesson_naming_another_tool_of_the_group_is_a_possible_conflict(self):
        self.record(**self.NPM_NOT_PNPM)
        r = self.add(lesson(rule="yarn is our package manager", why="one lockfile", scope={"always": True}))
        self.assert_refused(r, "L-0001", "names yarn where it names npm, pnpm", "--supersedes L-0001")
        self.assertEqual(r.err.count("\n  - L-"), 1, r.err)

    def test_a_rival_tool_named_in_a_longer_rule_is_still_a_possible_conflict(self):
        self.record(**self.NPM_NOT_PNPM)
        r = self.add(lesson(rule="Use yarn as the package manager for installing and managing packages.",
                            why="one lockfile", scope={"always": True}))
        self.assert_refused(r, "L-0001", "names yarn where it names npm, pnpm")
        self.assertEqual(r.err.count("\n  - L-"), 1, r.err)

    def test_rival_tools_in_scopes_that_do_not_overlap_are_not_a_conflict(self):
        self.record(**{**self.NPM_NOT_PNPM, "scope": {"paths": ["web/**"]}})
        r = self.add(lesson(rule="yarn is our package manager", why="one lockfile", scope={"paths": ["api/**"]}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.project.lesson_files()), 2)

    def test_a_rival_tool_on_a_block_lesson_is_refused_and_only_the_person_may_supersede_it(self):
        self.record(**self.NPM_NOT_PNPM)
        self.project.set_mode("L-0001", "block")
        yarn = json.dumps(lesson(rule="yarn is our package manager", why="one lockfile", scope={"always": True}))
        r = self.project.nsit("add", stdin=yarn, env={"CLAUDECODE": "1"})
        self.assert_refused(r, "L-0001", "names yarn where it names npm, pnpm")
        r = self.project.nsit("add", "--supersedes", "L-0001", stdin=yarn, env={"CLAUDECODE": "1"})
        self.assertEqual(r.code, 2, r)
        self.assertIn("only the person can", r.err)
        self.assertEqual(self.archived(), [])
        self.assertEqual(len(self.project.lesson_files()), 1)

    # --- choosing ------------------------------------------------------------------------------

    def test_only_one_choice_may_be_given(self):
        self.record(**PNPM)
        r = self.add(lesson(**NPM), "--supersedes", "L-0001", "--distinct")
        self.assert_refused(r, "only one")

    def test_supersedes_needs_an_active_lesson(self):
        self.record(**PNPM)
        r = self.add(lesson(**NPM), "--supersedes", "L-0042")
        self.assert_refused(r, "L-0042")
        self.assertEqual(self.archived(), [])

    def test_a_choice_without_its_id_is_refused(self):
        self.record(**PNPM)
        for flag in ("--supersedes", "--update"):
            r = self.add(lesson(**NPM), flag)
            self.assert_refused(r, flag)

    def test_unknown_flags_and_stray_words_are_refused(self):
        self.record(**PNPM)
        self.assert_refused(self.add(lesson(**NPM), "--force"), "--force")
        self.assert_refused(self.add(lesson(**NPM), "L-0001"), "L-0001")

    def test_an_invalid_lesson_is_still_refused_for_what_is_missing_before_any_conflict_check(self):
        self.record(**PNPM)
        data = lesson(**NPM)
        del data["why"]
        self.assert_refused(self.add(data), "missing why")

    def test_polarity_must_be_forbid_or_require(self):
        r = self.add(lesson(target="lockfile", polarity="maybe"))
        self.assert_refused(r, "polarity")

    # --- the turn, the hooks and the secrets ----------------------------------------------------

    def test_a_refused_add_does_not_settle_the_flagged_turn(self):
        self.record(**PNPM)
        self.s.say("actually we use npm now")
        self.add(lesson(**NPM))
        self.assertIsNone(self.project.turn()["recorded"])

    def test_supersede_and_update_settle_the_turn(self):
        self.record(**PNPM)
        self.s.say("actually we use npm now")
        self.add(lesson(**NPM), "--supersedes", "L-0001")
        self.assertEqual(self.project.turn()["recorded"], "add")
        self.s.say("same again please: we use npm now")
        self.add(lesson(**NPM))
        self.assertEqual(self.project.turn()["recorded"], "update")

    def test_the_choices_run_without_a_permission_prompt(self):
        for cmd in ("nsit add --supersedes L-0001 <<'EOF'\n{}\nEOF",
                    "nsit add --update L-0001 <<'EOF'\n{}\nEOF",
                    "nsit add --distinct <<'EOF'\n{}\nEOF"):
            r = self.s.pre_bash(cmd)
            self.assertEqual(r.json()["hookSpecificOutput"]["permissionDecision"], "allow", cmd)

    def test_an_added_command_is_not_approved_just_because_it_has_a_choice(self):
        r = self.s.pre_bash("nsit add --distinct; rm -rf x")
        self.assertNotEqual((r.json() if r.out.strip() else {}).get("hookSpecificOutput", {})
                            .get("permissionDecision"), "allow")

    def test_the_refusal_lists_lessons_without_secrets(self):
        self.record(**PNPM)
        self.project.lesson_files()[0].write_text(
            self.project.lesson_files()[0].read_text().replace(
                "Use pnpm to install packages.", "Use pnpm. Token ghp_" + "a" * 36))
        r = self.add(lesson(**NPM))
        self.assert_refused(r, "L-0001")
        self.assertNotIn("ghp_" + "a" * 36, r.err)


if __name__ == "__main__":
    unittest.main()
