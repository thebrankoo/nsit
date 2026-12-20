"""Issue #8: count violations, escalate, and block a rule that keeps getting broken."""
from concurrent.futures import ThreadPoolExecutor

from harness import PluginTest, Session, lesson

FREEZE = lesson(rule="Do not change files in src/pages/pricing/.", why="The redesign is rewriting that page.",
                source={"by": "user", "words": "leave src/pages/pricing alone until the redesign lands"},
                scope={"paths": ["src/pages/pricing/**"]})
NO_NPM = lesson(rule="Use pnpm, not npm, to install packages.", why="npm rewrites the lockfile.",
                source={"by": "user", "words": "we use pnpm here, npm rewrites the lockfile"},
                scope={"commands": ["^npm (i|install|add)( |$)"]})
CONVENTION = lesson(rule="Billing code keeps money as integer cents.", scope={"paths": ["src/billing/**"]})
PRICING = "src/pages/pricing/Plans.tsx"
LEGACY = {**FREEZE, "rule": "Do not change files in src/legacy/.", "scope": {"paths": ["src/legacy/**"]},
          "source": {"by": "user", "words": "Don't touch src/legacy/ until feature/redesign is merged"}}


def decision(result):
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse", out
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class Base(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def add(self, data, expect=0):
        r = self.s.add(data)
        self.assertEqual(r.code, expect, r)
        return r

    def add_remind(self, data):
        """Add a lesson, then put it back to remind by hand, as a person editing the file would: a leave-alone
        rule on a path starts in block, and these tests are about what a remind lesson does."""
        r = self.add(data)
        self.project.set_mode("L-0001", "remind")
        return r

    def mode(self, lid="L-0001"):
        return self.project.field(lid, "mode")

    def violations(self, lid="L-0001"):
        return self.project.field(lid, "violations")


class StartingMode(Base):
    def test_a_never_lesson_with_a_path_scope_starts_in_block(self):
        self.add({**FREEZE, "rule": "Never change files in src/legacy/.", "scope": {"paths": ["src/legacy/**"]},
                  "source": {"by": "user", "words": "never change files in src/legacy"}})
        self.assertEqual(self.mode(), "block")

    def test_must_not_in_the_persons_words_counts_too(self):
        self.add({**FREEZE, "source": {"by": "user", "words": "you must not touch src/pages/pricing"}})
        self.assertEqual(self.mode(), "block")

    def test_a_never_lesson_with_a_command_scope_starts_in_block(self):
        self.add({**NO_NPM, "rule": "Never install with npm.", "source": {"by": "user", "words": "never use npm here"}})
        self.assertEqual(self.mode(), "block")

    def test_a_never_only_in_claudes_rule_text_starts_in_remind(self):
        self.add({**NO_NPM, "rule": "Use pnpm, never npm, to install or add packages."})
        self.assertEqual(self.mode(), "remind")

    def test_never_mind_in_the_persons_words_is_not_never(self):
        self.add({**NO_NPM, "source": {"by": "user", "words": "never mind the tests, we use pnpm"}})
        self.assertEqual(self.mode(), "remind")

    def test_rule_only_never_with_nothing_to_check_starts_in_remind_without_the_gate_note(self):
        r = self.add({**FREEZE, "rule": "Never use floats for money.", "scope": {"always": True},
                      "source": {"by": "user", "words": "we keep money as cents"}})
        self.assertEqual(self.mode(), "remind")
        self.assertNotIn("stays at gate", r.out)

    def test_a_never_lesson_with_nothing_to_check_caps_at_gate(self):
        words = {"source": {"by": "user", "words": "never do this"}}
        self.add({**FREEZE, "rule": "Never use floats for money.", "scope": {"always": True}, **words})
        self.add({**FREEZE, "rule": "Never email customers from the invoice jobs.", "scope": {"tasks": ["invoice", "email"]}, **words})
        self.assertEqual((self.mode("L-0001"), self.mode("L-0002")), ("gate", "gate"))

    def test_target_plus_polarity_is_something_to_check(self):
        self.add({**FREEZE, "rule": "Never use parseFloat for money.", "scope": {"always": True},
                  "target": "parseFloat", "polarity": "forbid",
                  "source": {"by": "user", "words": "never use parseFloat for money"}})
        self.assertEqual(self.mode(), "block")

    def test_a_never_rule_about_what_is_written_in_a_folder_is_not_checkable_by_the_folder(self):
        r = self.add({**CONVENTION, "rule": "Never use floats for money in billing code.",
                      "source": {"by": "user", "words": "never use floats for money in billing"}})
        self.assertEqual(self.mode(), "gate")
        self.assertIn("gate", r.out)
        self.s.post_edit("src/billing/fees.js")
        self.s.post_edit("src/billing/fees.js")
        self.assertEqual((self.mode(), self.violations()), ("gate", 0))

    def test_a_block_lesson_about_a_bare_file_name_refuses_the_file_in_a_subfolder(self):
        self.add({**FREEZE, "rule": "Never change package.json.", "scope": {"paths": ["package.json"]},
                  "source": {"by": "user", "words": "never change package.json"}})
        self.assertEqual(self.mode(), "block")
        what, reason = decision(self.s.pre_edit("web/package.json"))
        self.assertEqual(what, "deny")
        self.assertIn("L-0001", reason)

    def test_a_checkable_leave_alone_rule_starts_in_block_without_never(self):
        r = self.add(LEGACY)
        self.assertEqual(self.mode(), "block")
        self.assertIn("refused every time", r.out)

    def test_the_first_and_second_write_to_a_leave_alone_path_are_refused(self):
        self.add(LEGACY)
        later = Session(self.project)
        later.start()
        for _ in range(2):
            what, reason = decision(later.pre_edit("src/legacy/old-report.js"))
            self.assertEqual(what, "deny")
            self.assertIn("L-0001", reason)

    def test_a_path_rule_that_is_not_a_leave_alone_rule_starts_in_remind(self):
        self.add({**CONVENTION, "rule": "Use integer cents in src/billing/."})
        self.assertEqual(self.mode(), "remind")

    def test_a_leave_alone_rule_without_a_path_scope_does_not_start_in_block(self):
        self.add({**FREEZE, "scope": {"always": True}})
        self.add({**FREEZE, "rule": "Leave the invoice templates alone.", "scope": {"tasks": ["invoice", "email"]}})
        self.assertEqual((self.mode("L-0001"), self.mode("L-0002")), ("remind", "remind"))

    def test_never_mind_is_not_never(self):
        self.add({**CONVENTION, "source": {"by": "user", "words": "never mind the tests, keep money as cents"}})
        self.assertEqual(self.mode(), "remind")

    def test_the_message_confirms_what_the_mode_means(self):
        self.assertIn("refused every time", self.add({**FREEZE, "rule": "Never change files in src/legacy/."}).out)

    def test_a_lesson_without_never_wording_starts_in_remind(self):
        self.add(CONVENTION)
        self.add(NO_NPM)
        self.assertEqual((self.mode("L-0001"), self.mode("L-0002")), ("remind", "remind"))
        self.assertEqual(self.violations(), 0)


class EscalationByEdits(Base):
    def test_two_violating_edits_move_a_remind_lesson_to_block_and_the_third_is_refused_for_good(self):
        self.add_remind(FREEZE)
        self.assertEqual(self.s.pre_edit(PRICING).out, "")  # remind: nothing stops the first two
        first = self.s.post_edit(PRICING)
        self.assertIn("L-0001", first.context())
        self.assertEqual((self.mode(), self.violations()), ("remind", 1))
        self.assertEqual(self.s.pre_edit(PRICING).out, "")
        second = self.s.post_edit(PRICING)
        self.assertIn("block", second.context())
        self.assertEqual((self.mode(), self.violations()), ("block", 2))
        for _ in range(3):  # every time, not once
            what, reason = decision(self.s.pre_edit(PRICING))
            self.assertEqual(what, "deny")
            self.assertIn("L-0001", reason)
            self.assertIn("Do not change files in src/pages/pricing/.", reason)

    def test_every_edit_tool_counts(self):
        self.add_remind(FREEZE)
        self.s.post_edit(PRICING, tool="Write")
        self.s.post_edit(PRICING, tool="MultiEdit")
        self.assertEqual(self.mode(), "block")
        self.assertEqual(decision(self.s.pre_edit(PRICING, tool="NotebookEdit"))[0], "deny")

    def test_escalations_are_logged(self):
        self.add_remind(FREEZE)
        self.s.post_edit(PRICING)
        self.s.post_edit(PRICING)
        entry = next(e for e in self.project.log() if e.get("action") == "escalate")
        self.assertEqual((entry["id"], entry["from"], entry["to"], entry["violations"]),
                         ("L-0001", "remind", "block", 2))

    def test_an_edit_outside_the_scope_is_no_violation(self):
        self.add_remind(FREEZE)
        self.s.post_edit("src/pages/home/Home.tsx")
        self.s.post_edit("src/pages/home/Home.tsx")
        self.assertEqual((self.mode(), self.violations()), ("remind", 0))

    def test_an_edit_in_the_scope_of_a_convention_is_no_violation(self):
        self.add(CONVENTION)
        self.s.post_edit("src/billing/fees.js")
        self.s.post_edit("src/billing/fees.js")
        self.assertEqual((self.mode(), self.violations()), ("remind", 0))

    def test_a_block_lesson_that_was_never_violated_does_not_refuse_other_edits(self):
        self.add_remind(FREEZE)
        self.s.post_edit(PRICING)
        self.s.post_edit(PRICING)
        self.assertEqual(self.s.pre_edit("src/pages/home/Home.tsx").out, "")

    def test_a_gate_lesson_escalates_the_same_way(self):
        self.add_remind(FREEZE)
        self.project.set_mode("L-0001", "gate")
        self.s.post_edit(PRICING)
        self.s.post_edit(PRICING)
        self.assertEqual(self.mode(), "block")

    def test_parallel_violations_are_all_counted(self):
        self.add_remind(FREEZE)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: self.s.post_edit(PRICING), range(2)))
        self.assertEqual(self.violations(), 2)

    def test_an_ended_lesson_is_left_alone(self):
        self.add_remind(FREEZE)
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace('status: "active"', 'status: "ended"', 1))
        self.s.post_edit(PRICING)
        self.assertEqual(self.violations(), 0)


class Targets(Base):
    FLOATS = lesson(rule="Do not use parseFloat for money in billing code.", scope={"paths": ["src/billing/**"]},
                    target="parseFloat", polarity="forbid")

    def test_forbid_counts_an_edit_that_brings_the_target_in(self):
        self.add(self.FLOATS)
        self.s.post_edit("src/billing/fees.js", new_string="const a = parseFloat(x)")
        self.assertEqual(self.violations(), 1)
        self.s.post_edit("src/billing/fees.js", new_string="const a = toCents(x)")
        self.assertEqual(self.violations(), 1)

    def test_a_target_the_edit_only_keeps_as_context_is_not_brought_in(self):
        self.add(self.FLOATS)
        self.s.post_edit("src/billing/fees.js", old_string="a = parseFloat(x)", new_string="b = parseFloat(x)")
        self.assertEqual(self.violations(), 0)
        self.s.post_edit("src/billing/fees.js", old_string="a = parseFloat(x)",
                         new_string="b = parseFloat(x) + parseFloat(y)")
        self.assertEqual(self.violations(), 1)

    def test_a_block_lesson_refuses_the_edit_that_brings_the_target_in_and_only_that_one(self):
        self.add(self.FLOATS)
        self.project.set_mode("L-0001", "block")
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js", new_string="toCents(x)"))[0], "deny")  # the gate
        self.assertEqual(self.s.pre_edit("src/billing/fees.js", new_string="toCents(x)").out, "")
        for _ in range(2):
            what, reason = decision(self.s.pre_edit("src/billing/fees.js", new_string="parseFloat(x)"))
            self.assertEqual(what, "deny")
            self.assertIn("L-0001", reason)
        multi = self.s.pre_edit("src/billing/fees.js", tool="MultiEdit",
                                edits=[{"old_string": "a", "new_string": "parseFloat(x)"}])
        self.assertEqual(decision(multi)[0], "deny")
        write = self.s.pre_edit("src/billing/new.js", tool="Write", content="parseFloat(x)")
        self.assertEqual(decision(write)[0], "deny")

    def test_require_is_judged_on_commands_only(self):
        self.add(lesson(rule="Install with a frozen lockfile.", scope={"commands": ["^pnpm install"]},
                        target="--frozen-lockfile", polarity="require"))
        self.s.bash_ok("pnpm install --frozen-lockfile")
        self.assertEqual(self.violations(), 0)
        self.s.bash_ok("pnpm install")
        self.assertEqual(self.violations(), 1)

    def test_a_phrase_target_never_blocks_a_file_write(self):
        self.add(lesson(rule="Billing files must follow the money handling convention.",
                        scope={"paths": ["src/billing/**"]}, target="money handling", polarity="require"))
        self.s.post_edit("src/billing/a.js", tool="Write", content="x = 1\n")
        self.s.post_edit("src/billing/a.js", tool="Write", content="x = 2\n")
        self.assertEqual((self.mode(), self.violations()), ("remind", 0))

    def test_a_target_with_no_path_scope_covers_edits_and_commands_anywhere(self):
        self.add(lesson(rule="Never skip the git hooks.", scope={"always": True}, target="--no-verify",
                        polarity="forbid", source={"by": "user", "words": "never skip the git hooks"}))
        self.assertEqual(self.mode(), "block")
        self.assertEqual(decision(self.s.pre_bash("git commit -m x --no-verify"))[0], "deny")
        self.assertEqual(decision(self.s.pre_edit("README.md", new_string="use --no-verify"))[0], "deny")
        self.assertEqual(self.s.pre_bash("git commit -m x").out, "")


class Commands(Base):
    def test_a_block_lesson_refuses_a_command_that_matches_its_regex_every_time(self):
        self.add({**NO_NPM, "rule": "Never install with npm.", "source": {"by": "user", "words": "never use npm here"}})
        for _ in range(3):
            what, reason = decision(self.s.pre_bash("npm install left-pad"))
            self.assertEqual(what, "deny")
            self.assertIn("Never install with npm.", reason)
        self.assertEqual(decision(self.s.pre_bash("cd app && npm i"))[0], "deny")
        self.assertEqual(self.s.pre_bash("pnpm add left-pad").out, "")

    def test_the_plugins_own_command_is_never_refused(self):
        self.add({**NO_NPM, "rule": "Never install with npm.", "scope": {"commands": ["nsit"]}})
        what, _ = decision(self.s.pre_bash("nsit list"))
        self.assertEqual(what, "allow")

    def test_two_violating_commands_move_a_remind_lesson_to_block(self):
        self.add(NO_NPM)
        self.assertEqual(self.s.pre_bash("npm install a").out, "")
        self.assertIn("L-0001", self.s.bash_ok("npm install a").context())
        self.s.bash_ok("npm install b")
        self.assertEqual((self.mode(), self.violations()), ("block", 2))
        self.assertEqual(decision(self.s.pre_bash("npm install c"))[0], "deny")

    def test_the_command_that_works_is_no_violation_of_a_lesson_learned_from_its_failure(self):
        self.s.bash_failed("make test", error="make: *** No rule to make target 'test'")
        self.assertIn("F-0001", self.s.bash_ok("make test -j4").context())
        self.add({"rule": "Run the tests with make test -j4.", "why": "Plain make test hangs.",
                  "source": {"by": "failure"}, "scope": {"commands": ["^make test"]}, "from_failure": "F-0001"})
        self.s.bash_ok("make test -j4")
        self.assertEqual(self.violations(), 0)
        self.s.bash_ok("make test")
        self.assertEqual(self.violations(), 1)

    def test_a_command_that_matches_no_lesson_counts_nothing(self):
        self.add(NO_NPM)
        self.s.bash_ok("pnpm add a")
        self.s.bash_ok("nsit list")
        self.assertEqual(self.violations(), 0)


class FailureLessonCommands(Base):
    """Issue #25: only repeating the command that failed breaks a lesson learned from a failure."""
    RULE = "Run the tests with npm test -- --run."

    def learn(self, worked=True, **over):
        self.s.bash_failed("npm test", error="Error: watch mode needs a terminal")
        if worked:
            self.s.bash_ok("npm test -- --run")
        self.add({"rule": self.RULE, "why": "Plain npm test waits for a keypress.", "source": {"by": "failure"},
                  "scope": {"commands": ["^npm test"]}, "from_failure": "F-0001", **over})
        self.assertEqual(self.violations(), 0)

    def test_the_working_command_with_an_argument_or_after_a_cd_is_no_violation(self):
        self.learn()
        self.s.bash_ok("npm test -- --run src/a.test.ts")
        self.s.bash_ok("cd web && npm test -- --run")
        self.s.bash_ok("FOO=1 npm test -- --run && echo done")
        self.assertEqual((self.mode(), self.violations()), ("remind", 0))

    def test_in_block_mode_the_working_command_goes_through_and_the_failed_one_is_refused(self):
        self.learn(rule="Never run npm test without --run.")
        self.assertEqual(self.mode(), "remind")  # a failure lesson has no words of the person's (#69)
        self.project.set_mode("L-0001", "block")
        self.assertIn("[nsit gate]", decision(self.s.pre_bash("npm test -- --run"))[1])  # shown once, as for any lesson
        self.assertEqual(self.s.pre_bash("npm test -- --run src/a.test.ts").out, "")
        self.assertEqual(self.s.pre_bash("cd web && npm test -- --run").out, "")
        self.assertEqual(decision(self.s.pre_bash("npm test"))[0], "deny")
        self.assertEqual(decision(self.s.pre_bash("cd web && npm test"))[0], "deny")

    def test_repeating_the_failed_command_counts_alone_or_inside_a_longer_command(self):
        self.learn()
        self.s.bash_ok("npm test")
        self.assertEqual(self.violations(), 1)
        self.s.bash_ok("cd web && npm test && echo done")
        self.assertEqual(self.violations(), 2)

    def test_a_repeat_counts_behind_sudo_env_time_and_a_pipe_even_when_the_failed_command_had_one_too(self):
        self.s.bash_failed("sudo FOO=1 npm  test", error="Error: watch mode needs a terminal")
        self.add({"rule": self.RULE, "why": "Plain npm test waits for a keypress.", "source": {"by": "failure"},
                  "scope": {"commands": ["^npm test"]}, "from_failure": "F-0001"})
        for n, command in enumerate(["time nice npm test", "env A=1 npm test | tee out"], 1):  # two move it to block
            self.s.bash_ok(command)
            self.assertEqual(self.violations(), n, command)

    def test_the_failed_command_with_an_argument_is_not_a_repeat(self):
        self.learn()
        self.s.bash_ok("npm test src/a.test.ts")
        self.assertEqual(self.violations(), 0)

    def test_without_a_known_working_command_only_the_failed_one_counts(self):
        self.learn(worked=False)
        self.s.bash_ok("npm test -- --run")
        self.assertEqual(self.violations(), 0)
        self.s.bash_ok("npm test")
        self.assertEqual(self.violations(), 1)

    def test_a_lesson_with_no_failure_behind_it_still_counts_every_match(self):
        self.add(NO_NPM)
        self.s.bash_ok("npm install a")
        self.s.bash_ok("npm install a --save-dev")
        self.assertEqual(self.violations(), 2)


class RepeatedCorrections(Base):
    MONEY = lesson(rule="Keep money amounts as integer cents.", scope={"paths": ["src/billing/**"]},
                   target="parseFloat", polarity="forbid")

    def test_a_repeated_correction_counts_as_a_violation(self):
        self.add(self.MONEY)
        r = self.s.say("I told you already, keep money as integer cents")
        self.assertEqual(self.violations(), 1)
        self.assertIn("L-0001", r.context())
        self.assertEqual(self.mode(), "remind")

    def test_two_of_them_escalate_to_block_when_the_plugin_can_check_it(self):
        self.add(self.MONEY)
        self.s.say("I told you already, keep money as integer cents")
        self.s.say("no, again: money is integer cents")
        self.assertEqual((self.mode(), self.violations()), ("block", 2))

    def test_without_anything_to_check_they_escalate_only_to_gate(self):
        self.add(lesson())
        self.s.say("I told you already, keep money as integer cents")
        self.s.say("no, again: money is integer cents")
        self.assertEqual((self.mode(), self.violations()), ("gate", 2))
        self.s.say("how many times: integer cents for money")
        self.assertEqual((self.mode(), self.violations()), ("gate", 3))

    def test_saying_it_again_in_the_same_words_counts_without_a_marker(self):
        self.s.say("keep money as integer cents everywhere")
        self.add(lesson(source={"by": "user", "words": "keep money as integer cents everywhere"}))
        self.s.say("keep money as integer cents everywhere")
        self.assertEqual(self.violations(), 1)

    def test_a_retraction_is_not_a_repeat(self):
        self.add(self.MONEY)
        r = self.s.say("Scratch that: ignore what I said about keeping money as integer cents, that was wrong.")
        self.assertNotIn("saying again", r.context())
        self.assertEqual(self.violations(), 0)

    def test_an_unrelated_message_counts_nothing_even_with_a_marker(self):
        self.add(self.MONEY)
        self.s.say("I told you, the login page needs a spinner")
        self.s.say("fix the failing tests again please")
        self.s.say("add a discount() helper for invoices")
        self.assertEqual(self.violations(), 0)

    def test_a_message_counts_against_the_lesson_it_repeats_and_no_other(self):
        self.add(self.MONEY)
        self.add(lesson(rule="Use pnpm to install packages.", source={"by": "user", "words": "use pnpm to install"},
                        scope={"commands": ["^npm install"]}))
        self.s.say("I told you already, keep money as integer cents")
        self.assertEqual((self.violations("L-0001"), self.violations("L-0002")), (1, 0))

    def test_the_message_that_states_a_lesson_does_not_count_against_it(self):
        self.s.say("keep money as integer cents, floats bit us")
        self.add(self.MONEY)
        self.assertEqual(self.violations(), 0)
