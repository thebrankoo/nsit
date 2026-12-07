"""A command scope says where a lesson applies; a matching command breaks the lesson only when the lesson
forbids that command (ADR 0007). A "do Y after X" lesson scoped to X must never refuse X."""
from harness import PluginTest, Session, lesson

AFTER_MERGE = lesson(rule="After an issue branch is merged into main, push main to origin as part of finishing the issue.",
                     why="The person asks to push main after every issue merge.",
                     source={"by": "user", "words": "Push it"},
                     scope={"commands": ["^git merge --no-ff"], "tasks": ["merge", "push"]})
NOT_NPM = lesson(rule="Use pnpm, not npm, to install packages.", why="npm rewrites the lockfile.",
                 source={"by": "user", "words": "we use pnpm here"}, scope={"commands": ["^npm (i|install|add)( |$)"]})
MERGE = "git merge --no-ff feature/1-x -m 'Merge #1'"


def decision(result):
    if not result.out.strip():
        return None
    return result.json()["hookSpecificOutput"].get("permissionDecision")


class Base(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def add(self, data, *flags):
        r = self.s.add(data, *flags)
        self.assertEqual(r.code, 0, r)

    def state(self, lid="L-0001"):
        return self.project.field(lid, "mode"), self.project.field(lid, "violations")


class TriggerCommands(Base):
    def test_the_command_a_lesson_follows_is_no_violation(self):
        self.add(AFTER_MERGE)
        for _ in range(3):
            self.assertNotEqual(decision(self.s.pre_bash(MERGE)), "deny")
            self.s.bash_ok(MERGE)
        self.assertEqual(self.state(), ("remind", 0))

    def test_it_is_still_shown_at_the_command(self):
        self.add(AFTER_MERGE)
        self.s.say("finish the issue")
        r = self.s.pre_bash(MERGE)
        self.assertNotEqual(decision(r), "deny")

    def test_a_said_again_trigger_lesson_moves_up_to_gate_not_block(self):
        self.add(AFTER_MERGE)
        for _ in range(2):
            self.s.say("I told you: push it after you merge, push main to origin")
        self.assertEqual(self.project.field("L-0001", "mode"), "gate")


class ForbiddingCommands(Base):
    def test_use_x_not_y_still_counts_and_moves_up_to_block(self):
        self.add(NOT_NPM)
        self.s.bash_ok("npm install a")
        self.s.bash_ok("npm install b")
        self.assertEqual(self.state(), ("block", 2))
        self.assertEqual(decision(self.s.pre_bash("npm install c")), "deny")

    def test_prohibition_wording_in_the_persons_words_counts(self):
        self.s.say("don't use npm here")  # kept words must be what the person typed (ADR 0009)
        self.add({**NOT_NPM, "rule": "Install packages with pnpm.",
                  "source": {"by": "user", "words": "don't use npm here"}})
        self.s.bash_ok("npm install a")
        self.assertEqual(self.state()[1], 1)

    def test_each_prohibition_word_counts(self):
        rules = ["Avoid npm for installs.", "Install with pnpm instead of npm.", "Prefer pnpm rather than npm.",
                 "Stop installing with npm.", "npm is no longer used for installs.", "Do not install with npm."]  # "never" starts in block: Commands in test_escalate_and_block
        for i, rule in enumerate(rules, 1):
            self.add({**NOT_NPM, "rule": rule, "source": {"by": "user", "words": rule}}, "--distinct")
        self.s.bash_ok("npm install a")
        for i in range(1, len(rules) + 1):
            self.assertGreaterEqual(self.project.field(f"L-{i:04d}", "violations"), 1, rules[i - 1])

    def test_a_forbidden_target_counts_whatever_the_wording(self):
        self.add(lesson(rule="Commit with the hooks on.", scope={"commands": ["^git commit"]},
                        target="--no-verify", polarity="forbid"))
        self.s.bash_ok("git commit -m x --no-verify")
        self.assertEqual(self.state()[1], 1)
