"""Issue #28: edge cases and special cases, the way a project really gets used: people editing the lesson files by
hand (the README invites it: "committed, yours to review"), branches that each add lessons and are merged, two
Claude sessions open in the same project, unusual folder names, broken scratch files, odd messages.

Tests marked `expectedFailure` are findings of #28: they state what should happen and fail today. When one is
fixed the test turns into an "unexpected success": remove its marker then."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import harness
from harness import PLUGIN, PluginTest, Project, Session, lesson

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
BILLING = lesson(rule="Billing keeps integer cents.", scope={"paths": ["src/billing/**"]})


def lesson_lines(text):
    return [line for line in (text or "").splitlines() if line.startswith("- [L-")]


class Edge(PluginTest):
    def git(self, *args, check=True):
        r = subprocess.run(GIT + list(args), cwd=self.project.root, capture_output=True, text=True)
        if check:
            self.assertEqual(r.returncode, 0, r)
        return r

    def session(self, prompt="work on the project"):
        s = Session(self.project)
        s.start()
        s.say(prompt)
        return s

    def record(self, data, *flags):
        r = self.session().add(data, *flags)
        self.assertEqual(r.code, 0, r)
        return r

    def edit_lesson(self, old, new, lesson_id="L-0001"):
        """Change a lesson file by hand, the way a person in an editor would."""
        f = next(f for f in self.project.lesson_files() if f.name.startswith(lesson_id))
        text = f.read_text()
        self.assertIn(old, text)
        f.write_text(text.replace(old, new, 1))
        return f

    def line(self, f, key):
        return next((line for line in f.read_text().splitlines() if line.startswith(key + ":")), None)


class HandEdits(Edge):
    """The frontmatter is one `key: <JSON>` per line, "valid YAML" (README). A person editing it may write YAML
    that is not JSON, or make a typo. Fixed in #36: a plain word is read as a word; a line that still can't be read
    holds the lesson back, and its file is never rewritten."""

    def test_a_typo_in_one_line_does_not_turn_a_folder_lesson_into_an_always_on_one(self):
        self.record(BILLING)
        self.edit_lesson('"paths": ["src/billing/**"]', '"paths": ["src/billing/**", ]')  # a trailing comma
        ctx = Session(self.project).start().context()
        self.assertNotIn("Billing keeps integer cents.", ctx)

    def test_a_line_that_cannot_be_read_is_left_as_the_person_wrote_it(self):
        self.record(BILLING)
        f = self.edit_lesson('"paths": ["src/billing/**"]', '"paths": ["src/billing/**", ]')
        Session(self.project).start()
        self.assertIn("src/billing/**", self.line(f, "scope"))

    def test_an_unquoted_yaml_value_is_read_as_yaml_reads_it(self):
        self.record(BILLING)
        f = self.edit_lesson('mode: "remind"', "mode: gate")
        s = self.session()
        (self.project.root / "src" / "billing").mkdir(parents=True)
        (self.project.root / "src" / "billing" / "a.js").write_text("a\n")
        self.assertTrue(s.pre_edit("src/billing/a.js").out, "the first edit of a gate-mode folder is refused")
        self.assertEqual(self.line(f, "mode"), 'mode: "gate"')

    def test_an_unquoted_status_keeps_the_lesson_active(self):
        self.record(lesson(rule="Always-on rule X.", scope={"always": True}))
        self.edit_lesson('status: "active"', "status: active")
        self.assertIn("Always-on rule X.", Session(self.project).start().context())

    def test_a_mode_in_capitals_still_counts(self):
        self.record(lesson(rule="Never change files in src/legacy/.", scope={"paths": ["src/legacy/**"]}))
        self.edit_lesson('mode: "block"', 'mode: "BLOCK"')
        s = self.session()
        (self.project.root / "src" / "legacy").mkdir(parents=True)
        (self.project.root / "src" / "legacy" / "a.js").write_text("a\n")
        r = s.pre_edit("src/legacy/a.js")
        self.assertTrue(r.out, "the first edit of a block-mode folder is refused")

    # --- #36: a line the plugin cannot read holds the lesson back; the file is never touched ---------------

    TYPO = ('"paths": ["src/billing/**"]', '"paths": ["src/billing/**", ]')  # a trailing comma

    def always_on(self):
        self.record(lesson(rule="Always-on rule X.", scope={"always": True}))

    def test_a_lesson_with_an_unreadable_line_is_not_injected_gated_or_blocked(self):
        self.record(BILLING)
        self.project.set_mode("L-0001", "gate")
        self.edit_lesson(*self.TYPO)
        s = self.session()
        (self.project.root / "src" / "billing").mkdir(parents=True)
        (self.project.root / "src" / "billing" / "a.js").write_text("a\n")
        self.assertFalse(s.pre_edit("src/billing/a.js").out, "a held-back gate lesson does not refuse the edit")
        self.assertNotIn("Billing keeps", s.read("src/billing/a.js").out)

    def test_a_lesson_with_an_unreadable_line_is_not_blocked_on(self):
        self.record(lesson(rule="Do not run the seed script.", scope={"commands": [r"\bseed\.sh\b"]}))
        self.project.set_mode("L-0001", "block")
        self.edit_lesson('"commands": ["\\\\bseed\\\\.sh\\\\b"]', '"commands": ["\\\\bseed\\\\.sh\\\\b", ]')
        self.assertFalse(self.session().pre_bash("./seed.sh").out)

    def test_session_start_names_the_lesson_and_every_key_that_cannot_be_read(self):
        self.always_on()
        self.edit_lesson('status: "active"', 'status: "active')
        self.edit_lesson("scope: ", "scope: [1, ")
        r = Session(self.project).start()
        self.assertNotIn("Always-on rule X.", r.context())
        self.assertIn("L-0001", r.context())
        self.assertIn("`status`", r.context())
        self.assertIn("`scope`", r.context())
        self.assertIn("L-0001", r.json()["systemMessage"], "the person is told too")

    def test_the_file_is_byte_for_byte_the_same_after_session_start(self):
        self.record(BILLING)
        f = self.edit_lesson(*self.TYPO)
        f.write_text(f.read_text().replace("## Why", "## Why (edited by hand)"))  # the body drifted too
        before = f.read_bytes()
        Session(self.project).start()
        self.assertEqual(f.read_bytes(), before)

    def test_the_lesson_applies_again_once_the_line_is_fixed(self):
        self.always_on()
        f = self.edit_lesson('status: "active"', 'status: "active')
        self.assertNotIn("Always-on rule X.", Session(self.project).start().context())
        f.write_text(f.read_text().replace('status: "active', 'status: "active"'))
        r = Session(self.project).start()
        self.assertIn("Always-on rule X.", r.context())
        self.assertNotIn("systemMessage", r.json())

    def test_nsit_list_shows_an_unreadable_lesson_apart_from_the_active_ones(self):
        self.record(BILLING)
        self.edit_lesson(*self.TYPO)
        out = self.project.nsit("list").out
        self.assertIn("Unreadable", out)
        self.assertIn("L-0001", out)
        self.assertIn("scope", out)
        self.assertNotIn("[remind]", out, "it is not listed as active")

    def test_nsit_end_refuses_an_unreadable_lesson_and_leaves_it_alone(self):
        self.record(BILLING)
        f = self.edit_lesson(*self.TYPO)
        before = f.read_bytes()
        r = self.project.nsit("end", "L-0001", "--because", "no longer needed")
        self.assertEqual(r.code, 2, r)
        self.assertIn("scope", r.err)
        self.assertEqual(f.read_bytes(), before)
        self.assertTrue(f.exists())

    def test_an_unreadable_id_line_names_the_file(self):
        self.always_on()
        f = self.edit_lesson('id: "L-0001"', 'id: "L-0001')
        ctx = Session(self.project).start().context()
        self.assertIn(f.name, ctx)
        self.assertIn("`id`", ctx)

    def test_a_file_that_is_not_a_lesson_is_ignored_without_a_word(self):
        d = self.project.store / "lessons"
        d.mkdir(parents=True)
        (d / "notes.md").write_text('---\nrule: "x"\nscope: [1, \n---\n')  # frontmatter, but not named like a lesson
        (d / "empty.md").write_text("")
        (d / "notes.txt").write_text("hello")
        r = Session(self.project).start()
        self.assertNotIn("notes", r.context() or "")
        self.assertNotIn("systemMessage", r.json())

    # --- #41: a line that is missing, not mistyped ------------------------------------------------------------

    def delete_line(self, key, lesson_id="L-0001"):
        f = next(f for f in self.project.lesson_files() if f.name.startswith(lesson_id))
        f.write_text("".join(line for line in f.read_text().splitlines(True) if not line.startswith(key + ":")))
        return f

    def test_a_deleted_line_that_changes_what_a_lesson_does_holds_it_back(self):
        for key in ("status", "mode", "rule", "scope"):
            with self.subTest(key=key):
                self.project = Project.make(self)
                self.always_on()
                f = self.delete_line(key)
                before = f.read_bytes()
                r = Session(self.project).start()
                self.assertNotIn("Always-on rule X.", r.context())
                self.assertIn(f"the `{key}` line is missing", r.context())
                self.assertIn("L-0001", r.json()["systemMessage"])
                self.assertEqual(f.read_bytes(), before, "the file is never rewritten")
                listed = self.project.nsit("list")
                self.assertEqual(listed.code, 0, listed)
                self.assertIn("Unreadable", listed.out)
                ended = self.project.nsit("end", "L-0001", "--because", "x")
                self.assertEqual(ended.code, 2, ended)
                self.assertEqual(f.read_bytes(), before)

    def test_a_deleted_scope_line_does_not_make_a_folder_lesson_always_on(self):
        self.record(BILLING)
        self.delete_line("scope")
        s = self.session()
        self.assertNotIn("Billing keeps", s.read("src/billing/a.js").out)
        self.assertNotIn("Billing keeps", Session(self.project).start().context())

    def test_a_scope_of_null_counts_as_missing(self):
        self.always_on()
        self.edit_lesson(self.line(self.project.lesson_files()[0], "scope"), "scope: null")
        r = Session(self.project).start()
        self.assertNotIn("Always-on rule X.", r.context())
        self.assertIn("the `scope` line is missing", r.context())

    def test_a_missing_line_is_named_as_missing_and_a_bad_one_as_unreadable(self):
        self.always_on()
        self.delete_line("mode")
        self.edit_lesson('status: "active"', 'status: "active')
        ctx = Session(self.project).start().context()
        self.assertIn("the `mode` line is missing", ctx)
        self.assertIn("the `status` line can't be read", ctx)

    def test_a_deleted_line_that_changes_nothing_leaves_the_lesson_applied(self):
        for key in ("why", "source", "until", "anchors", "violations", "supersedes"):
            with self.subTest(key=key):
                self.project = Project.make(self)
                self.always_on()
                self.delete_line(key)
                r = Session(self.project).start()
                self.assertEqual(r.code, 0, r)
                self.assertIn("Always-on rule X.", r.context())
                self.assertNotIn("systemMessage", r.json())
                self.assertEqual(self.project.nsit("list").code, 0)
                self.assertEqual(self.session().bash_ok("true").code, 0)

    def test_a_file_named_like_a_lesson_with_no_id_line_is_named(self):
        self.always_on()
        f = self.delete_line("id")
        before = f.read_bytes()
        r = Session(self.project).start()
        self.assertNotIn("Always-on rule X.", r.context())
        self.assertIn(f.name, r.context())
        self.assertIn("the `id` line is missing", r.context())
        self.assertEqual(f.read_bytes(), before)
        self.assertIn(f.name, self.project.nsit("list").out)

    def test_an_unknown_mode_or_status_holds_the_lesson_back(self):
        for key, old, new in (("mode", 'mode: "remind"', 'mode: "strict"'), ("status", 'status: "active"', 'status: "actve"')):
            with self.subTest(key=key):
                self.project = Project.make(self)
                self.always_on()
                f = self.edit_lesson(old, new)
                before = f.read_bytes()
                ctx = Session(self.project).start().context()
                self.assertNotIn("Always-on rule X.", ctx)
                self.assertIn(f"`{key}`", ctx)
                self.assertEqual(f.read_bytes(), before)

    def test_a_value_in_yaml_block_style_is_unreadable_not_empty(self):
        self.record(BILLING)
        f = self.edit_lesson(self.line(self.project.lesson_files()[0], "scope"),
                             'scope:\n  paths:\n    - "src/billing/**"')
        before = f.read_bytes()
        ctx = Session(self.project).start().context()
        self.assertIn("`scope`", ctx)
        self.assertEqual(f.read_bytes(), before)

    def test_a_plain_word_where_an_object_belongs_is_unreadable_and_breaks_no_hook(self):
        self.record(BILLING)
        f = self.edit_lesson(self.line(self.project.lesson_files()[0], "scope"), "scope: src/billing")
        s = self.session()
        self.assertEqual(s.start().code, 0)
        self.assertEqual(s.read("src/billing/a.js").code, 0)
        self.assertIn("scope", self.project.nsit("list").out)
        self.assertIn("src/billing", f.read_text())

    def test_a_violation_count_that_is_not_a_number_starts_again_from_one(self):
        self.record(lesson(rule="Do not run the seed script.", scope={"commands": [r"\bseed\.sh\b"]}))
        self.edit_lesson("violations: 0", 'violations: "two"')
        self.session().bash_ok("./seed.sh")
        self.assertEqual(self.project.field("L-0001", "violations"), 1)

    def test_junk_in_the_lessons_folder_breaks_nothing(self):
        self.record(lesson(rule="Real rule here.", scope={"always": True}))
        d = self.project.store / "lessons"
        (d / "empty.md").write_text("")
        (d / "binary.md").write_bytes(b"\xff\xfe\x00\x01garbage")
        (d / "folder.md").mkdir()
        (d / "L-0099-no-id.md").write_text('---\nrule: "x"\n---\n')
        (d / "notes.txt").write_text("hello")
        r = Session(self.project).start()
        self.assertEqual(r.code, 0, r)
        self.assertIn("Real rule here.", r.context())
        self.assertEqual(self.session().add(lesson(rule="Second rule.", why="w2"), "--distinct").code, 0)
        self.assertEqual(self.project.nsit("list").code, 0)

    def test_ids_go_past_9999(self):
        self.record(lesson(rule="First.", scope={"always": True}))
        f = self.project.lesson_files()[0]
        f.rename(f.with_name("L-9999-first.md"))
        g = f.with_name("L-9999-first.md")
        g.write_text(g.read_text().replace('"L-0001"', '"L-9999"'))
        r = self.session().add(lesson(rule="Second rule here.", why="w2"), "--distinct")
        self.assertIn("L-10000", r.out)
        self.assertEqual(len(lesson_lines(Session(self.project).start().context())), 2)

    def test_a_lesson_that_cannot_be_rewritten_does_not_hide_the_others(self):
        self.record(lesson(rule="Always rule one.", scope={"always": True}))
        self.edit_lesson("## Why", "## Why (edited by hand)")  # the body drifted: session start rewrites it
        d = self.project.store / "lessons"
        os.chmod(d, 0o555)
        self.addCleanup(os.chmod, d, 0o755)
        ctx = Session(self.project).start().context()
        self.assertIsNotNone(ctx)
        self.assertIn("Always rule one.", ctx)


class UnwritableLessons(Edge):
    """Issue #31: a write the plugin makes to one lesson file fails (here: a read-only lessons folder). The lesson
    is kept and applied as read, the write is skipped and logged, and nothing else is lost."""

    def lock_lessons(self):
        d = self.project.store / "lessons"
        os.chmod(d, 0o555)
        self.addCleanup(os.chmod, d, 0o755)

    def skipped(self):
        """(lesson id, step) of each write the plugin logged as skipped."""
        return [(e["id"], e["step"]) for e in self.project.log() if e.get("action") == "write-skipped"]

    def test_session_start_still_gives_the_standing_instruction_and_every_lesson(self):
        self.record(lesson(rule="Always rule one.", scope={"always": True}))
        self.record(lesson(rule="Always rule two.", why="w2", scope={"always": True}), "--distinct")
        self.edit_lesson("## Why", "## Why (edited by hand)")  # L-0001 drifted: session start rewrites it
        self.lock_lessons()
        ctx = Session(self.project).start().context()
        self.assertIn("record it as a lesson", ctx)  # the standing instruction
        self.assertIn("Always rule one.", ctx)  # the lesson that could not be rewritten, as read
        self.assertIn("Always rule two.", ctx)

    def test_the_skipped_rewrite_is_logged(self):
        self.record(lesson(rule="Always rule one.", scope={"always": True}))
        self.edit_lesson("## Why", "## Why (edited by hand)")
        self.lock_lessons()
        Session(self.project).start()
        self.assertEqual(self.skipped(), [("L-0001", "render")])

    def test_a_lesson_whose_end_condition_is_met_but_cannot_be_moved_stays_and_the_rest_still_come(self):
        self.record(lesson(rule="Always rule one.", scope={"always": True},
                           until={"kind": "path_exists", "path": "done.flag"}))
        self.record(lesson(rule="Always rule two.", why="w2", scope={"always": True}), "--distinct")
        (self.project.root / "done.flag").write_text("done\n")
        self.lock_lessons()
        ctx = Session(self.project).start().context()
        self.assertIn("record it as a lesson", ctx)
        self.assertIn("Always rule one.", ctx)  # not ended: it stays as it was
        self.assertIn("Always rule two.", ctx)
        self.assertIn(("L-0001", "end"), self.skipped())
        self.assertEqual(len(self.project.lesson_files()), 2)
        self.assertFalse((self.project.store / "archive").exists() and any((self.project.store / "archive").iterdir()))

    def test_a_violation_that_cannot_be_counted_is_still_reported_and_logged(self):
        self.record(lesson(rule="Use pnpm, not npm, to install packages.", why="npm rewrites the lockfile.",
                           scope={"commands": ["^npm (i|install|add)( |$)"]}))
        s = self.session()
        self.lock_lessons()
        r = s.bash_ok("npm install left-pad")
        self.assertIn("Use pnpm, not npm, to install packages.", r.context() or "")  # still reported, as read
        self.assertIn(("L-0001", "violation"), self.skipped())


class MergedBranches(Edge):
    """Two branches each record a lesson, then are merged: a team using the plugin, or one person with branches."""

    def setUp(self):
        super().setUp()
        self.trunk = self.git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self.record(lesson(rule="First lesson on the trunk.", scope={"always": True}))
        self.commit("L-0001")
        self.git("checkout", "-q", "-b", "other")
        self.record(lesson(rule="Billing on the other branch rounds half up.", why="Tax office rule.",
                           scope={"paths": ["src/billing/**"]}), "--distinct")
        self.commit("other adds L-0002")
        self.git("checkout", "-q", self.trunk)
        self.record(lesson(rule="Billing on the trunk keeps integer cents.", why="Floats broke totals.",
                           scope={"paths": ["src/billing/**"]}), "--distinct")
        self.commit("trunk adds L-0002")
        self.merged = self.git("merge", "--no-edit", "other", check=False)
        if self.merged.returncode:  # resolve as a person would: keep both sides of every conflicted file
            for rel in self.git("diff", "--name-only", "--diff-filter=U").stdout.split():
                path = self.project.root / rel
                path.write_text("".join(l for l in path.read_text().splitlines(True)
                                        if not l.startswith(("<<<<<<<", "=======", ">>>>>>>"))))
            self.commit("merge other")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def test_the_merge_needs_no_hand_resolution(self):  # #34: .gitattributes union-merges log.jsonl
        self.assertEqual(self.merged.returncode, 0, self.merged.stdout + self.merged.stderr)

    def test_both_sides_log_lines_are_kept(self):
        log = (self.project.store / "log.jsonl").read_text()
        self.assertIn("integer cents", log)
        self.assertIn("rounds half up", log)

    def test_both_lessons_apply_after_the_merge(self):  # #38: session start renumbers the later L-0002
        s = self.session()
        ctx = s.read("src/billing/fees.js").context()
        self.assertIn("integer cents", ctx)
        self.assertIn("rounds half up", ctx)

    def test_new_ids_continue_after_the_highest(self):
        r = self.session().add(lesson(rule="Another rule about owls.", why="owls"), "--distinct")
        self.assertIn("L-0004", r.out)  # #38: the session start renumbered the second L-0002 to L-0003


class TwoSessionsInOneProject(Edge):
    """Two terminals with Claude open in the same folder. Each session's lessons keep their own source."""

    def test_a_lesson_recorded_in_one_session_keeps_that_sessions_words_and_id(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("from now on money is always integer cents, floats bit us")
        b.start()
        b.say("what does fees.js do?")
        r = a.add(lesson(rule="Money is integer cents.", source={"by": "user", "words": "money is always integer cents"}))
        self.assertEqual(r.code, 0, r)
        text = self.project.lesson_files()[0].read_text()
        self.assertIn(a.id, text)
        self.assertIn("money is always integer cents", text)
        self.assertNotIn("what does fees.js do?", text)

    def test_a_remark_flagged_in_one_session_is_not_lost_when_another_starts(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("until the redesign is merged leave src/legacy alone")
        b.start()
        b.say("hello")
        self.assertEqual(self.project.draft_files(), [])  # still A's pending turn: A can record it itself
        a.end()
        (draft,) = self.project.draft_files()
        self.assertIn("until the redesign is merged leave src/legacy alone", draft.read_text())

    def test_another_session_starting_does_not_show_this_sessions_lessons_again(self):
        self.record(lesson(rule="Billing code uses integer cents.", scope={"paths": ["src/billing/**"]}))
        a, b = Session(self.project), Session(self.project)
        a.start()
        self.assertTrue(a.read("src/billing/fees.js").out)
        b.start()
        self.assertFalse(a.read("src/billing/fees.js").out)
        self.assertTrue(b.read("src/billing/fees.js").out)  # B has its own record

    def test_a_session_end_leaves_no_state_behind(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("what does fees.js do?")
        b.start()
        b.say("and tax.js?")
        a.end()
        self.assertEqual(self.project.turn(), self.project.turn(b))  # B's turn is untouched
        self.assertIsNone(self.project.turn(a))
        self.assertEqual(sorted(p.name for p in (self.project.store / ".state").iterdir() if p.is_dir()),
                         [b.id])

    def test_a_session_gone_for_a_day_is_swept_and_its_remark_kept_as_a_draft(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("until the redesign is merged leave src/legacy alone")  # then A crashes: no SessionEnd
        folder = self.project.store / ".state" / a.id
        day_ago = time.time() - 25 * 3600
        for f in [folder, *folder.iterdir()]:
            os.utime(f, (day_ago, day_ago))
        b.start()
        self.assertFalse(folder.exists())
        (draft,) = self.project.draft_files()
        self.assertIn("leave src/legacy alone", draft.read_text())

    def test_a_remark_left_in_the_layout_before_40_is_kept_as_a_draft_and_the_old_files_go(self):
        a = Session(self.project)
        a.start()
        a.say("until the redesign is merged leave src/legacy alone")
        a.read("README.md")
        state = self.project.store / ".state"
        for f in (state / a.id).iterdir():  # where an older version kept them
            f.rename(state / f.name)
        (state / a.id).rmdir()
        Session(self.project).start()
        (draft,) = self.project.draft_files()
        self.assertIn("leave src/legacy alone", draft.read_text())
        self.assertEqual([f.name for f in state.iterdir() if f.is_file() and not f.name.endswith(".lock")], [])

    def test_a_session_idle_for_less_than_a_day_is_kept(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("what does fees.js do?")
        b.start()
        self.assertIsNotNone(self.project.turn(a))

    def test_the_cli_in_the_persons_own_terminal_takes_the_session_that_spoke_last(self):
        a, b = Session(self.project), Session(self.project)
        a.start()
        a.say("from now on money is always integer cents, floats bit us")
        time.sleep(0.02)  # mtime order
        b.start()
        b.say("from now on prices are shown with two decimals")
        r = self.project.nsit("add", stdin=json.dumps(lesson(
            rule="Prices show two decimals.", source={"by": "user", "words": "prices are shown with two decimals"})))
        self.assertEqual(r.code, 0, r)
        self.assertIn(b.id, self.project.lesson_files()[0].read_text())


class Paths(Edge):
    """Folder and file names as real projects have them."""

    def shown_for(self, glob, rel):
        self.record(lesson(rule=f"A rule for {glob}.", scope={"paths": [glob]}))
        s = self.session()
        return bool(s.read(rel).out)

    def test_spaces_accents_parentheses_and_braces(self):
        for glob, rel in (("docs/My Notes/**", "docs/My Notes/a.md"), ("src/café/**", "src/café/menu.py"),
                          ("app/(auth)/**", "app/(auth)/login.tsx"), ("src/{a,b}/**", "src/b/x.js")):
            with self.subTest(glob=glob):
                project = Project.make(self)
                s = Session(project)
                s.start()
                s.say("x")
                self.assertEqual(s.add(lesson(rule=f"A rule for {glob}.", scope={"paths": [glob]})).code, 0)
                s2 = Session(project)
                s2.start()
                s2.say("y")
                self.assertTrue(s2.read(rel).out)

    def test_a_folder_named_in_brackets_is_matched_literally(self):
        self.assertTrue(self.shown_for("app/[id]/**", "app/[id]/page.tsx"))

    def test_a_catch_all_route_folder_is_matched_literally(self):
        self.assertTrue(self.shown_for("app/[...slug]/**", "app/[...slug]/page.tsx"))

    def test_a_bracket_group_still_works_as_a_class(self):
        self.assertTrue(self.shown_for("logs/file[0-9].txt", "logs/file7.txt"))

    def test_a_negated_group_is_only_a_class(self):
        self.record(lesson(rule="A rule for the not-a folders.", scope={"paths": ["data/[!a]/**"]}))
        self.assertTrue(self.session().read("data/b/x.csv").out)
        self.assertFalse(Session(self.project).read("data/[!a]/x.csv").out)

    def test_a_folder_named_in_brackets_does_not_match_a_one_letter_folder(self):
        # `app/[id]/**` also matches app/i/ and app/d/ (#39 decision); the escaped form matches only the route
        self.record(lesson(rule="A rule for the [id] route.", scope={"paths": ["app/[[]id[]]/**"]}))
        s = self.session()
        self.assertTrue(s.read("app/[id]/page.tsx").out)
        self.assertFalse(Session(self.project).read("app/i/page.tsx").out)

    def test_an_optional_catch_all_route_folder_is_matched_literally(self):
        self.assertTrue(self.shown_for("app/[[...slug]]/**", "app/[[...slug]]/page.tsx"))

    def test_a_plain_bracketed_folder_covers_everything_inside(self):
        self.assertTrue(self.shown_for("app/[id]", "app/[id]/page.tsx"))

    def test_a_one_character_group_does_not_match_its_own_text(self):
        self.record(lesson(rule="A rule for folder a.", scope={"paths": ["data/[a]/**"]}))
        self.assertTrue(self.session().read("data/a/x.csv").out)
        self.assertFalse(Session(self.project).read("data/[a]/x.csv").out)

    def test_a_relative_path_from_a_subfolder(self):
        self.record(BILLING)
        s = self.session()
        payload = {**s._base("PostToolUse"), "cwd": str(self.project.root / "src"), "tool_name": "Read",
                   "tool_input": {"file_path": "billing/fees.js"}, "tool_response": {}, "tool_use_id": "t1"}
        self.assertIn("integer cents", self.project.hook(payload).context())

    def test_a_symlinked_project_folder(self):
        self.record(BILLING)
        link = Path(tempfile.mkdtemp(prefix="nsit-link-")) / "project-link"
        self.addCleanup(shutil.rmtree, link.parent, True)
        link.symlink_to(self.project.root)
        s = self.session()
        r = s.post_tool("Read", {"file_path": str(link / "src" / "billing" / "fees.js")})
        self.assertIn("integer cents", r.context())

    def test_project_and_plugin_folders_with_spaces_and_accents(self):
        tmp = Path(tempfile.mkdtemp(prefix="nsit edge ")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        plugin = tmp / "my plugins" / "nsit solution"
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("__pycache__"))
        root = tmp / "my project ü"
        root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        project = Project(root)
        payload = {"session_id": "s1", "transcript_path": "/x", "cwd": str(root), "hook_event_name": "SessionStart",
                   "source": "startup"}
        # the command hooks.json gives Claude Code, with the plugin root it substitutes
        hook = subprocess.run(["/bin/sh", "-c", f'sh "{plugin}/hooks/nsit-hook"'], input=json.dumps(payload),
                              capture_output=True, text=True,
                              env=project.env(CLAUDE_PROJECT_DIR=str(root), CLAUDE_PLUGIN_ROOT=str(plugin)))
        self.assertIn("nsit add", hook.stdout)
        add = subprocess.run([str(plugin / "bin" / "nsit"), "add"], input=json.dumps(lesson()), capture_output=True,
                             text=True, cwd=root, env=project.env())
        self.assertEqual(add.returncode, 0, add.stderr)
        self.assertEqual(len(list((root / ".claude" / "nsit" / "lessons").glob("L-0001-*.md"))), 1)


class BrokenScratch(Edge):
    """Every scratch file garbled (a crash mid-write, a bad merge of a gitignored file someone committed)."""

    def test_every_hook_and_command_keeps_working(self):
        s = self.session("from now on x")
        s.add(BILLING)
        for name in ("turn.json", "shown.json"):
            (self.project.store / ".state" / name).write_text("{not json")
        (self.project.store / "failures.json").write_text("[1, 2, {")
        (self.project.store / "remarks.json").write_text('{"a": 1}')
        calls = {"message": lambda: s.say("from now on y"), "read": lambda: s.read("src/billing/a.js"),
                 "stop": lambda: s.stop(), "failure": lambda: s.bash_failed("make x", "Exit code 1\nboom"),
                 "success": lambda: s.bash_ok("make y"), "skip": lambda: self.project.nsit("skip", "--reason", "r"),
                 "add": lambda: s.add(lesson(rule="Other rule zz.", why="w"), "--distinct"),
                 "list": lambda: self.project.nsit("list"), "start": lambda: Session(self.project).start()}
        for name, call in calls.items():
            with self.subTest(call=name):
                r = call()
                self.assertEqual(r.code, 0, r)
                self.assertEqual(r.err, "")


class OddMessages(Edge):
    def test_empty_blank_nul_emoji_and_line_separators(self):
        s = self.session()
        for text in ("", "   \n\t", "\x00\x00", "🙂" * 5000, "a b from now on c d", "﻿bom first"):
            with self.subTest(text=text[:8]):
                r = s.say(text)
                self.assertEqual(r.code, 0, r)
                self.assertEqual(r.err, "")
                if r.out:
                    r.json()


class Listing(Edge):
    """Story 75: `nsit list` shows active, drafts, stale and ended lessons. Fixed in #32: an "Ended" section lists
    the archive last, newest first, one short line each with the reason, at most LIST_ENDED then a count."""

    def ended_section(self, out):
        return harness.split_listing(out)[1]

    def end(self, lesson_id, reason, when):
        r = self.project.nsit("end", lesson_id, "--because", reason, env={"NSIT_NOW": when})
        self.assertEqual(r.code, 0, r)

    def test_nsit_list_shows_ended_lessons_as_well(self):
        self.record(lesson(rule="A rule that ended.", scope={"always": True}))
        self.project.nsit("end", "L-0001", "--because", "the migration is done")
        self.assertIn("A rule that ended.", self.project.nsit("list").out)

    def test_an_ended_lesson_is_listed_with_its_reason_and_not_as_active(self):
        self.record(lesson(rule="A rule that ended.", scope={"always": True}))
        self.end("L-0001", "the migration is done", "2026-12-01T10:00:00Z")
        out = self.project.nsit("list").out
        self.assertTrue(out.startswith("No active lessons.\n"), out)
        self.assertIn("L-0001 A rule that ended. (the migration is done)", self.ended_section(out))

    def test_a_superseded_lesson_is_listed_with_the_lesson_that_replaced_it(self):
        self.record(lesson(rule="Use pnpm to install packages.", why="the lock file is pnpm's"))
        r = self.session().add(lesson(rule="Use npm to install packages.", why="we moved back"), "--supersedes", "L-0001")
        self.assertEqual(r.code, 0, r)
        section = self.ended_section(self.project.nsit("list").out)
        self.assertIn("L-0001 Use pnpm to install packages. (superseded by L-0002)", section)
        self.assertNotIn("L-0002", section.replace("superseded by L-0002", ""))

    def test_newest_first(self):
        for n in (1, 2, 3):
            self.record(lesson(rule=f"Rule {n}.", why=f"why {n}", scope={"paths": [f"dir{n}/**"]}), "--distinct")
        self.end("L-0002", "second", "2026-12-01T10:00:00Z")
        self.end("L-0001", "first", "2026-12-03T10:00:00Z")
        self.end("L-0003", "third", "2026-12-02T10:00:00Z")
        ids = [line.split()[0] for line in self.ended_section(self.project.nsit("list").out).splitlines()[1:]]
        self.assertEqual(ids, ["L-0001", "L-0003", "L-0002"])

    def test_at_most_ten_then_a_count_of_the_rest(self):
        self.record(lesson(rule="A rule that ended.", scope={"always": True}))
        self.end("L-0001", "done", "2026-12-01T10:00:00Z")
        archive = self.project.store / "lessons" / "archive"
        (src,) = archive.glob("*.md")
        text = src.read_text()
        for n in range(2, 15):  # 14 archived lessons in all, the copies ended later than the original
            (archive / f"L-{n:04d}-copy.md").write_text(
                text.replace('"L-0001"', f'"L-{n:04d}"').replace("2026-12-01T10", f"2026-12-{n:02d}T10"))
        lines = self.ended_section(self.project.nsit("list").out).splitlines()
        self.assertEqual(len(lines), 1 + 10 + 1, lines)
        self.assertEqual(lines[1].split()[0], "L-0014")
        self.assertEqual(lines[-1], "and 4 more in .claude/nsit/lessons/archive/")

    def test_no_archive_or_an_empty_one_leaves_the_listing_as_it_was(self):
        self.record(lesson(rule="A rule that holds.", scope={"always": True}))
        before = self.project.nsit("list").out
        self.assertNotIn("Ended", before)
        (self.project.store / "lessons" / "archive").mkdir(exist_ok=True)
        self.assertEqual(self.project.nsit("list").out, before)

    def test_a_hand_edited_archive_file_does_not_break_the_listing(self):
        self.record(lesson(rule="A rule that ended.", scope={"always": True}))
        self.end("L-0001", "done", "2026-12-01T10:00:00Z")
        (f,) = (self.project.store / "lessons" / "archive").glob("*.md")
        text = f.read_text()
        ended = next(line for line in text.splitlines() if line.startswith("ended:"))
        f.write_text(text.replace(ended, 'ended: "done by hand"')
                     .replace('rule: "A rule that ended."', 'rule: "A rule\\nthat ended."'))
        r = self.project.nsit("list")
        self.assertEqual((r.code, r.err), (0, ""), r)
        self.assertIn("L-0001 A rule that ended. (", self.ended_section(r.out))

    def test_an_archive_file_that_cannot_be_read_is_still_counted(self):
        self.record(lesson(rule="A rule that ended.", scope={"always": True}))
        self.end("L-0001", "done", "2026-12-01T10:00:00Z")
        archive = self.project.store / "lessons" / "archive"
        (src,) = archive.glob("*.md")
        text = src.read_text()
        for n in range(2, 12):  # 11 readable in all
            (archive / f"L-{n:04d}-copy.md").write_text(text.replace('"L-0001"', f'"L-{n:04d}"'))
        broken = archive / "L-0012-broken.md"
        broken.write_text(text.replace('"L-0001"', '"L-0012"'))
        broken.chmod(0)
        self.addCleanup(broken.chmod, 0o644)
        lines = self.ended_section(self.project.nsit("list").out).splitlines()
        self.assertEqual(lines[-1], "and 2 more in .claude/nsit/lessons/archive/")

    def test_a_long_rule_or_reason_still_makes_one_short_line(self):
        self.record(lesson(rule="Keep this rule " + "very " * 50 + "long.", scope={"always": True}))
        self.end("L-0001", "because " + "of this and that " * 20, "2026-12-01T10:00:00Z")
        (line,) = self.ended_section(self.project.nsit("list").out).splitlines()[1:]
        self.assertLessEqual(len(line), 160, line)
        self.assertTrue(line.startswith("L-0001 Keep this rule very"), line)


if __name__ == "__main__":
    unittest.main()
