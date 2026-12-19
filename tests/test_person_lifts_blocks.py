"""Issue #44: only the person lifts a gate or block lesson.

Claude runs `nsit` through its Bash tool, where Claude Code sets CLAUDECODE=1. There, `nsit end`, `nsit add
--update` and `nsit add --supersedes` refuse a gate or block lesson and change nothing. The person runs the same
commands in their own terminal, and a remind lesson stays free for both (ADR 0012)."""
import json
import re

from harness import PluginTest, Session, lesson

CLAUDE = {"CLAUDECODE": "1"}
NO_VERIFY = lesson(rule="Never commit with --no-verify.", why="The hooks run the tests.",
                   source={"by": "user", "words": "never use --no-verify"},
                   scope={"commands": ["^git commit"]}, target="--no-verify", polarity="forbid")
PNPM = lesson(rule="Use pnpm to install packages.", why="npm rewrites the lockfile.",
              source={"by": "user", "words": "we use pnpm here"}, scope={"tasks": ["install", "dependencies"]})
FREEZE = lesson(rule="Do not change files in src/pages/pricing/.", why="The redesign is rewriting that page.",
                source={"by": "user", "words": "leave src/pages/pricing alone"},
                scope={"paths": ["src/pages/pricing/**"]})
PRICING = "src/pages/pricing/Plans.tsx"


class Base(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def record(self, data, mode=None):
        r = self.project.nsit("add", "--distinct", stdin=json.dumps(data))
        self.assertEqual(r.code, 0, r)
        lid = r.out.split()[1].rstrip(":")
        if mode:
            self.project.set_mode(lid, mode)
        return lid

    def nsit(self, *args, data=None, claude=True):
        stdin = json.dumps(data) if data is not None else ""
        return self.project.nsit(*args, stdin=stdin, env=CLAUDE if claude else None)

    def snapshot(self):
        """Every file under lessons/ (archive too) and the log: what a refusal must leave as it was."""
        d = self.project.store / "lessons"
        files = {str(p.relative_to(d)): p.read_text() for p in sorted(d.rglob("*.md"))}
        return files, self.project.log()

    def archived(self):
        d = self.project.store / "lessons" / "archive"
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def assert_refused(self, r, before, lid, mode, verb="lift"):
        self.assertEqual(r.code, 2, r)
        self.assertIn("put the command in your reply", r.err)  # #69
        self.assertIn("nsit skip", r.err)
        self.assertIn(f"{lid} is a {mode} lesson, and only the person can {verb} it. Nothing was changed.", r.err)
        self.assertIn(f'nsit end {lid} --because "…"', r.err)
        self.assertIn(f"or edit or delete .claude/nsit/lessons/{lid}-", r.err)
        self.assertEqual(self.snapshot(), before)


class ClaudeIsRefused(Base):
    def test_end_on_a_block_lesson_is_refused_with_the_exact_text(self):
        lid = self.record(NO_VERIFY)
        self.assertEqual(self.project.field(lid, "mode"), "block")
        before = self.snapshot()
        r = self.nsit("end", lid, "--because", "not needed")
        self.assert_refused(r, before, lid, "block")
        [f] = self.project.lesson_files()
        self.assertEqual(r.err, (
            f"nsit end: {lid} is a block lesson, and only the person can lift it. Nothing was changed. Tell them "
            f"why it should end. They can run nsit end {lid} --because \"…\" in their own terminal, or edit or "
            f"delete .claude/nsit/lessons/{f.name}. Always put the command in your reply, even when they asked for a "
            f"short reply. nsit skip is no answer: a durable remark that can't be recorded is still told to the "
            f"person.\n"))

    def test_end_on_a_gate_lesson_is_refused(self):
        lid = self.record(PNPM, mode="gate")
        before = self.snapshot()
        self.assert_refused(self.nsit("end", lid, "--because", "x"), before, lid, "gate")

    def test_update_of_a_block_or_gate_lesson_is_refused(self):
        for mode in ("block", "gate"):
            with self.subTest(mode=mode):
                lid = self.record({**PNPM, "rule": f"Use pnpm ({mode}) to install."}, mode=mode)
                before = self.snapshot()
                r = self.nsit("add", "--update", lid, data={**PNPM, "rule": "Use anything.", "scope": {"paths": ["nowhere/**"]}})
                self.assert_refused(r, before, lid, mode, verb="change")
                self.assertTrue(r.err.startswith(f"nsit add: {lid} is a {mode} lesson"), r.err)

    def test_supersedes_of_a_block_lesson_is_refused(self):
        lid = self.record(NO_VERIFY)
        before = self.snapshot()
        r = self.nsit("add", "--supersedes", lid, data={**PNPM, "rule": "Commit however you like."})
        self.assert_refused(r, before, lid, "block", verb="change")

    def test_a_supersedes_list_mixing_remind_and_block_is_refused_as_a_whole(self):
        remind = self.record(PNPM)
        block = self.record(NO_VERIFY)
        before = self.snapshot()
        r = self.nsit("add", "--supersedes", remind, "--supersedes", block,
                      data={**PNPM, "rule": "Use bun to install packages."})
        self.assert_refused(r, before, block, "block", verb="change")
        self.assertEqual(self.archived(), [])

    def test_an_id_in_another_case_or_with_spaces_does_not_slip_through(self):
        lid = self.record(NO_VERIFY)
        before = self.snapshot()
        for bad in (lid.lower(), f" {lid} ", f"{lid} "):
            with self.subTest(id=bad):
                r = self.nsit("end", bad, "--because", "x")
                self.assertEqual(r.code, 2, r)
                self.assertEqual(self.snapshot(), before)
                r = self.nsit("add", "--update", bad, data={**PNPM, "rule": "Anything goes."})
                self.assertEqual(r.code, 2, r)
                self.assertEqual(self.snapshot(), before)
                r = self.nsit("add", "--supersedes", bad, data={**PNPM, "rule": "Anything goes."})
                self.assertEqual(r.code, 2, r)
                self.assertEqual(self.snapshot(), before)

    def test_an_id_with_spaces_reaches_the_lesson_and_is_refused_as_a_block(self):
        lid = self.record(NO_VERIFY)
        before = self.snapshot()
        for flag in ("--update", "--supersedes"):
            with self.subTest(flag=flag):
                r = self.nsit("add", flag, f" {lid} ", data={**PNPM, "rule": "Anything goes."})
                self.assert_refused(r, before, lid, "block", verb="change")

    def test_a_lesson_escalated_to_block_mid_session_is_protected_from_then_on(self):
        lid = self.record(FREEZE, mode="remind")
        self.assertEqual(self.nsit("end", lid, "--because", "x").code, 0)  # remind: free
        lid = self.record(FREEZE, mode="remind")
        for _ in range(2):
            self.s.pre_edit(PRICING)
            self.s.post_edit(PRICING)
        self.assertEqual(self.project.field(lid, "mode"), "block")
        before = self.snapshot()
        self.assert_refused(self.nsit("end", lid, "--because", "x"), before, lid, "block")

    def test_a_block_lesson_with_a_text_end_condition_is_ended_only_by_the_person(self):
        lid = self.record({**NO_VERIFY, "until": "the CI migration is done"})
        before = self.snapshot()
        self.assert_refused(self.nsit("end", lid, "--because", "CI migrated"), before, lid, "block")
        r = self.nsit("end", lid, "--because", "CI migrated", claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.lesson_files(), [])

    def test_the_same_block_lesson_said_again_is_left_as_it_is(self):
        lid = self.record(NO_VERIFY)
        before = self.snapshot()
        r = self.nsit("add", data={**NO_VERIFY, "target": None, "why": "Changed my mind."})
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"{lid} is already recorded", r.out)
        self.assertEqual(self.snapshot()[0], before[0])

    def test_the_same_block_lesson_from_a_draft_still_completes_the_draft(self):
        lid = self.record(NO_VERIFY)
        self.s.say("never use --no-verify, I said")
        self.s.stop()
        self.s.stop(active=True)
        [draft] = self.project.draft_files()
        did = draft.stem
        r = self.nsit("add", data={**NO_VERIFY, "from_draft": did})
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"{lid} is already recorded", r.out)
        self.assertEqual(self.project.draft_files(), [])


class ThePersonCan(Base):
    def test_end_update_and_supersedes_work_without_claudecode(self):
        a = self.record(NO_VERIFY)
        r = self.nsit("end", a, "--because", "the hooks are gone", claude=False)
        self.assertEqual(r.code, 0, r)
        [archived] = self.archived()
        self.assertIn('"by": "person"', archived.read_text())
        self.assertEqual([e for e in self.project.log() if e["action"] == "end"][-1]["by"], "person")

        b = self.record(PNPM, mode="gate")
        r = self.nsit("add", "--update", b, data={**PNPM, "rule": "Use pnpm, never npm."}, claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"Updated {b}", r.out)

        c = self.record(FREEZE, mode="block")
        r = self.nsit("add", "--supersedes", c, data={**FREEZE, "rule": "Leave src/pages/ alone."}, claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"Superseded {c}", r.out)


class RemindStaysFree(Base):
    def test_a_plain_preference_stated_with_a_never_in_claudes_rule_can_be_replaced(self):  # #69
        pnpm = {**PNPM, "rule": "Use pnpm, never npm, to install or add packages.",
                "source": {"by": "user", "words": "btw we use pnpm here, npm rewrites the lockfile"},
                "scope": {"commands": ["^npm (i|install|add)\\b"]}}
        lid = self.record(pnpm)
        self.assertEqual(self.project.field(lid, "mode"), "remind")
        r = self.nsit("add", "--supersedes", lid, data={**PNPM, "rule": "Use npm to install packages.",
                      "source": {"by": "user", "words": "we dropped pnpm, we use npm now"}})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(len(self.archived()), 1)

    def test_claude_ends_updates_and_supersedes_a_remind_lesson(self):
        a = self.record(PNPM)
        r = self.nsit("end", a, "--because", "we moved to bun")
        self.assertEqual(r.code, 0, r)
        [archived] = self.archived()
        self.assertIn('"by": "claude"', archived.read_text())
        self.assertEqual([e for e in self.project.log() if e["action"] == "end"][-1]["by"], "claude")

        b = self.record(FREEZE, mode="remind")
        r = self.nsit("add", "--update", b, data={**FREEZE, "rule": "Do not touch src/pages/pricing/."})
        self.assertEqual(r.code, 0, r)
        r = self.nsit("add", "--supersedes", b, data={**FREEZE, "rule": "Leave src/pages/ alone."})
        self.assertEqual(r.code, 0, r)


class UpdateKeepsTargetAndPolarity(Base):
    def test_update_without_target_or_polarity_keeps_the_old_ones(self):
        lid = self.record({**PNPM, "target": "package manager", "polarity": "require"})
        r = self.nsit("add", "--update", lid, data={**PNPM, "rule": "Use pnpm for every install."})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.field(lid, "target"), "package manager")
        self.assertEqual(self.project.field(lid, "polarity"), "require")

    def test_an_explicit_null_clears_them(self):
        lid = self.record({**PNPM, "target": "package manager", "polarity": "require"})
        r = self.nsit("add", "--update", lid,
                      data={**PNPM, "rule": "Use pnpm for every install.", "target": None, "polarity": None})
        self.assertEqual(r.code, 0, r)
        text = next(f for f in self.project.lesson_files() if f.name.startswith(lid)).read_text()
        self.assertNotIn("package manager", text)
        self.assertNotIn('polarity: "require"', text)


class PendingLifts(Base):
    """ADR 0012: a refused end, update or supersede of a gate or block lesson keeps a pending lift in lifts.json,
    and the person's own change of that lesson drops it. A refusal writes nothing else (assert_refused)."""

    def lifts(self):
        f = self.project.store / "lifts.json"
        return json.loads(f.read_text()) if f.exists() else []

    def test_a_refused_end_of_a_block_lesson_keeps_one_pending_lift(self):
        lid = self.record(NO_VERIFY)
        before = self.snapshot()
        self.assert_refused(self.nsit("end", lid, "--because", "not needed"), before, lid, "block")
        [lift] = self.lifts()
        self.assertEqual(lift["id"], lid)
        self.assertEqual(lift["rule"], NO_VERIFY["rule"])
        self.assertEqual(lift["mode"], "block")
        self.assertEqual(lift["asked"], "end")
        self.assertEqual(lift["words"], "work on the project")

    def test_a_refused_update_of_a_gate_lesson_keeps_asked_update(self):
        lid = self.record(PNPM, mode="gate")
        before = self.snapshot()
        r = self.nsit("add", "--update", lid, data={**PNPM, "rule": "Use anything.", "scope": {"paths": ["x/**"]}})
        self.assert_refused(r, before, lid, "gate", verb="change")
        [lift] = self.lifts()
        self.assertEqual((lift["id"], lift["asked"]), (lid, "update"))

    def test_a_refused_supersedes_list_keeps_a_pending_lift_for_the_block_lesson_only(self):
        remind = self.record(PNPM)
        block = self.record(NO_VERIFY)
        before = self.snapshot()
        r = self.nsit("add", "--supersedes", remind, "--supersedes", block,
                      data={**PNPM, "rule": "Use bun to install packages."})
        self.assert_refused(r, before, block, "block", verb="change")
        [lift] = self.lifts()
        self.assertEqual((lift["id"], lift["asked"]), (block, "supersede"))

    def test_a_refused_supersedes_list_keeps_one_pending_lift_per_protected_lesson(self):
        block = self.record(NO_VERIFY)
        gate = self.record(FREEZE, mode="gate")
        r = self.nsit("add", "--supersedes", block, "--supersedes", gate,
                      data={**PNPM, "rule": "Commit however you like."})
        self.assertEqual(r.code, 2, r)
        self.assertEqual(sorted(e["id"] for e in self.lifts()), sorted([block, gate]))

    def test_refusing_the_same_lesson_twice_keeps_one_entry(self):
        lid = self.record(NO_VERIFY)
        self.nsit("end", lid, "--because", "x")
        self.nsit("end", lid, "--because", "y")
        self.assertEqual([e["id"] for e in self.lifts()], [lid])

    def test_claude_ending_a_remind_lesson_keeps_nothing(self):
        lid = self.record(PNPM)
        self.assertEqual(self.nsit("end", lid, "--because", "we moved to bun").code, 0)
        self.assertEqual(self.lifts(), [])

    def test_the_persons_own_commands_keep_nothing(self):
        a = self.record(NO_VERIFY)
        self.assertEqual(self.nsit("end", a, "--because", "gone", claude=False).code, 0)
        self.assertEqual(self.lifts(), [])
        b = self.record(PNPM, mode="gate")
        r = self.nsit("add", "--update", b, data={**PNPM, "rule": "Use pnpm, never npm."}, claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.lifts(), [])

    def test_the_persons_end_drops_the_pending_lift(self):
        lid = self.record(NO_VERIFY)
        self.assertEqual(self.nsit("end", lid, "--because", "x").code, 2)
        self.assertEqual([e["id"] for e in self.lifts()], [lid])
        r = self.nsit("end", lid, "--because", "CI migrated", claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.lifts(), [])

    def test_the_persons_update_drops_the_pending_lift(self):
        lid = self.record(PNPM, mode="gate")
        self.assertEqual(self.nsit("add", "--update", lid, data={**PNPM, "rule": "Use anything."}).code, 2)
        self.assertEqual([e["id"] for e in self.lifts()], [lid])
        r = self.nsit("add", "--update", lid, data={**PNPM, "rule": "Use pnpm, never npm."}, claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.lifts(), [])

    def test_the_persons_supersede_drops_the_pending_lift_of_the_archived_lesson(self):
        lid = self.record(NO_VERIFY)
        new = {**PNPM, "rule": "Commit however you like."}
        self.assertEqual(self.nsit("add", "--supersedes", lid, data=new).code, 2)
        self.assertEqual([e["id"] for e in self.lifts()], [lid])
        r = self.nsit("add", "--supersedes", lid, data=new, claude=False)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.lifts(), [])

    def test_lifts_json_is_gitignored(self):
        lid = self.record(NO_VERIFY)
        self.nsit("end", lid, "--because", "x")
        self.assertTrue((self.project.store / "lifts.json").exists())
        self.assertTrue(self.project.git_ignored(".claude/nsit/lifts.json"))


class Texts(Base):
    def test_the_standing_instruction_lets_claude_end_only_remind_lessons(self):
        ctx = Session(self.project).start().context()
        self.assertIn("When a remind lesson's \"Ends when\" condition has come true, end it: "
                      "`nsit end <id> --because \"<what happened>\"`. For a gate or block lesson, tell the person "
                      "instead: only they can lift it.", ctx)

    def test_the_block_refusal_no_longer_says_editing_is_how_claude_lifts_it(self):
        self.record(NO_VERIFY)
        out = self.s.pre_bash("git commit --no-verify -m wip").json()["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        reason = out["permissionDecisionReason"]
        self.assertIn("Only the person can lift this. If you think it should no longer apply, tell them why; "
                      "Claude can't end it.", reason)
        self.assertNotIn("by ending or editing the lesson file", reason)

    def test_the_hook_still_approves_these_exact_nsit_calls(self):
        for cmd in ('nsit end L-0001 --because "it is merged"', "nsit add --update L-0001 <<'EOF'\n{}\nEOF",
                    "nsit add --supersedes L-0001 <<'EOF'\n{}\nEOF"):
            with self.subTest(cmd=cmd):
                out = self.s.pre_bash(cmd).json()["hookSpecificOutput"]
                self.assertEqual(out["permissionDecision"], "allow")


class PendingLiftsAtSessionStart(Base):
    """ADR 0012: every session start names each pending lift to Claude (context) and to the person (systemMessage),
    with the lesson's rule and the command the person runs. A lift whose lesson was since ended, superseded,
    deleted, lowered to remind, or re-ruled is dropped and not shown."""
    HEAD = ("[nsit] The person asked to lift these gate or block lessons, and only they can. Tell them in your first "
            "reply, with the command to run in their own terminal (or they edit or delete the lesson file):")

    def lifts(self):
        f = self.project.store / "lifts.json"
        return json.loads(f.read_text()) if f.exists() else []

    def refuse_block(self):
        lid = self.record(NO_VERIFY)
        self.assertEqual(self.nsit("end", lid, "--because", "not needed").code, 2)
        return lid

    def line(self, lid, mode="block", asked="end", words="work on the project"):
        return (f'- [{lid}] {NO_VERIFY["rule"]} ({mode}; asked 2026-12-05 to {asked} it: "{words}") '
                f'Run: nsit end {lid} --because "…"')

    def test_a_refused_end_is_named_to_claude_and_to_the_person(self):
        lid = self.refuse_block()
        r = Session(self.project).start()
        ctx = r.context()
        self.assertIn(f"{self.HEAD}\n{self.line(lid)}", ctx)
        self.assertIn(f'nsit end {lid} --because "…"', ctx)
        msg = r.json().get("systemMessage")
        self.assertEqual(msg, f'[nsit] {lid} (block) is still in force: you asked to lift it, and only you can. '
                              f'Run: nsit end {lid} --because "…"')

    def test_it_is_shown_again_at_the_next_session_start(self):
        lid = self.refuse_block()
        Session(self.project).start()
        r = Session(self.project).start()
        self.assertIn(f"{self.HEAD}\n{self.line(lid)}", r.context())
        self.assertIn(f"{lid} (block) is still in force", r.json().get("systemMessage"))

    def test_the_persons_own_end_removes_it_from_the_next_start(self):
        lid = self.refuse_block()
        self.assertEqual(self.nsit("end", lid, "--because", "CI migrated", claude=False).code, 0)
        r = Session(self.project).start()
        self.assertNotIn("The person asked to lift", r.context())
        self.assertNotIn("is still in force", r.out)
        self.assertEqual(self.lifts(), [])

    def test_an_edited_rule_drops_it(self):
        lid = self.refuse_block()
        [f] = self.project.lesson_files()
        f.write_text(re.sub(r"^rule: .*$", 'rule: "Never commit with --no-verify, ever."', f.read_text(),
                            count=1, flags=re.M))
        r = Session(self.project).start()
        self.assertNotIn("The person asked to lift", r.context())
        self.assertNotIn("is still in force", r.out)
        self.assertEqual(self.lifts(), [])

    def test_a_lesson_lowered_to_remind_drops_it(self):
        lid = self.refuse_block()
        self.project.set_mode(lid, "remind")
        r = Session(self.project).start()
        self.assertNotIn("The person asked to lift", r.context())
        self.assertNotIn("is still in force", r.out)
        self.assertEqual(self.lifts(), [])

    def test_a_deleted_lesson_drops_it(self):
        lid = self.refuse_block()
        [f] = self.project.lesson_files()
        f.unlink()
        r = Session(self.project).start()
        self.assertNotIn("The person asked to lift", r.context())
        self.assertNotIn("is still in force", r.out)
        self.assertEqual(self.lifts(), [])

    def test_more_than_the_cap_gives_the_and_n_more_line(self):
        LIFTS_SHOWN = 5  # render.LIFTS_SHOWN
        for i in range(LIFTS_SHOWN + 1):
            lid = self.record(lesson(rule=f"Keep rule {i} in force.", why="Testing the cap.",
                                     source={"by": "user", "words": f"keep rule {i}"},
                                     scope={"tasks": [f"captask{i}", f"capcart{i}"]}), mode="block")
            self.assertEqual(self.nsit("end", lid, "--because", "x").code, 2)
        ctx = Session(self.project).start().context()
        self.assertEqual(ctx.count("Run: nsit end L-"), LIFTS_SHOWN)
        self.assertIn(f"- …and 1 more: run `nsit list`.", ctx)
