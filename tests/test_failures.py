"""Issue #13: the plugin learns from failed commands, so the next session doesn't fail the same way."""
import json
import os
import re
import unittest

from harness import PluginTest, Session, lesson

NPM_ERR = 'Exit code 1\nnpm error Missing script: "test"\nnpm error\nnpm error To see a list of scripts, run: npm run'
VITEST = "pnpm vitest run"


def failure_lesson(**over):
    """A failure lesson as Claude would send it, once the plugin has offered F-0001."""
    base = {"rule": "Run the tests with pnpm vitest run, not npm test.",
            "why": "The project has no npm test script.",
            "source": {"by": "failure"},
            "scope": {"commands": ["^npm test( |$)"]},
            "from_failure": "F-0001"}
    base.update(over)
    return base


def decision(result):
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class FailureTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("run the tests")

    def kept(self):
        return "\n".join(f.read_text() for f in self.project.store.rglob("*") if f.is_file())


class FixedInTheSameSession(FailureTest):
    def test_a_similar_command_that_succeeds_after_a_failure_prompts_for_a_lesson_with_the_evidence(self):
        self.assertEqual(self.s.bash_failed("npm test", NPM_ERR).out, "")
        r = self.s.bash_ok(VITEST)
        self.assertEqual(r.code, 0, r)
        ctx = r.context()
        self.assertIsNotNone(ctx, r)
        self.assertEqual(json.loads(r.out)["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("npm test", ctx)
        self.assertIn('Missing script: "test"', ctx)
        self.assertIn(VITEST, ctx)
        self.assertIn("F-0001", ctx)
        self.assertIn("from_failure", ctx)
        self.assertNotIn("Exit code", ctx)  # the error line, not the status line

    def test_the_prompt_comes_once_per_failure(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.assertIsNotNone(self.s.bash_ok(VITEST).context())
        self.assertIsNone(self.s.bash_ok(VITEST).context())

    def test_an_unrelated_command_that_succeeds_is_not_a_fix(self):
        self.s.bash_failed("npm test", NPM_ERR)
        for command in ("ls -la", "git status", "cat package.json"):
            with self.subTest(command=command):
                self.assertIsNone(self.s.bash_ok(command).context())

    def test_a_failure_alone_proposes_nothing(self):
        r = self.s.bash_failed("npm test", NPM_ERR)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(r.out, "")

    def test_the_same_command_succeeding_on_retry_is_not_a_lesson(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.assertIsNone(self.s.bash_ok("npm test").context())

    def test_an_interrupted_command_is_not_a_failure(self):
        self.s.bash_failed("npm test", "interrupted", interrupt=True)
        self.assertIsNone(self.s.bash_ok(VITEST).context())

    def test_failing_nsit_commands_are_not_failures(self):
        self.s.bash_failed("nsit add <<'EOF'\n{}\nEOF", "Exit code 2\nnsit add: nothing was recorded")
        self.assertIsNone(self.s.bash_ok("nsit list").context())
        self.assertFalse(list(self.project.store.glob("failures*")) and "nsit add" in self.kept())

    def test_a_failure_from_another_session_is_not_fixed_by_this_sessions_success(self):
        self.s.bash_failed("npm test", NPM_ERR)
        s2 = Session(self.project)
        s2.start()
        s2.say("run the tests")
        self.assertIsNone(s2.bash_ok(VITEST).context())


class FailedAgain(FailureTest):
    def test_the_same_failure_in_a_new_session_prompts_even_without_a_fix(self):
        self.assertEqual(self.s.bash_failed("npm test", NPM_ERR).out, "")
        s2 = Session(self.project)
        s2.start()
        s2.say("run the tests")
        r = s2.bash_failed("npm test", NPM_ERR)
        ctx = r.context()
        self.assertIsNotNone(ctx, r)
        self.assertEqual(json.loads(r.out)["hookSpecificOutput"]["hookEventName"], "PostToolUseFailure")
        self.assertIn("npm test", ctx)
        self.assertIn('Missing script: "test"', ctx)
        self.assertIn("F-0002", ctx)
        self.assertIn("from_failure", ctx)

    def test_the_same_failure_twice_in_one_session_is_not_enough(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.assertEqual(self.s.bash_failed("npm test", NPM_ERR).out, "")

    def test_a_different_error_is_not_the_same_failure(self):
        self.s.bash_failed("npm test", NPM_ERR)
        s2 = Session(self.project)
        s2.start()
        self.assertEqual(s2.bash_failed("npm test", "Exit code 1\nENOSPC: no space left on device").out, "")

    def test_a_third_session_is_prompted_again_while_nothing_is_recorded(self):
        self.s.bash_failed("npm test", NPM_ERR)
        for _ in range(2):
            s = Session(self.project)
            s.start()
            self.assertIsNotNone(s.bash_failed("npm test", NPM_ERR).context())


class RecordingIt(FailureTest):
    def fail_then_fix(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)

    def test_the_lesson_keeps_the_failing_command_and_error_line_as_evidence_and_is_scoped_to_the_command(self):
        self.fail_then_fix()
        r = self.s.add(failure_lesson())
        self.assertEqual(r.code, 0, r)
        text = self.project.lesson_files()[0].read_text()
        fm = dict(line.split(": ", 1) for line in text.split("---")[1].strip().splitlines())
        evidence = json.loads(fm["evidence"])
        self.assertEqual(evidence["command"], "npm test")
        self.assertEqual(evidence["error"], 'npm error Missing script: "test"')
        self.assertEqual(evidence["worked"], VITEST)
        self.assertEqual(json.loads(fm["scope"])["commands"], ["^npm test( |$)"])
        self.assertEqual(json.loads(fm["source"])["by"], "failure")
        self.assertIn("npm error Missing script", text.split("---", 2)[2])  # the body shows it too

    def test_the_lesson_file_says_it_applies_where_the_command_runs_not_everywhere(self):
        self.fail_then_fix()
        self.s.add(failure_lesson())
        body = self.project.lesson_files()[0].read_text()
        self.assertNotIn("always-on", body)
        self.assertIn("Commands: `^npm test( |$)`", body)

    def test_a_failure_lesson_without_a_command_scope_is_refused_with_the_fix(self):
        self.fail_then_fix()
        r = self.s.add(failure_lesson(scope={"paths": ["package.json"]}))
        self.assertNotEqual(r.code, 0)
        self.assertIn("scope.commands", r.err)
        self.assertIn("^npm test", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_an_unknown_failure_id_is_refused(self):
        self.fail_then_fix()
        r = self.s.add(failure_lesson(from_failure="F-0099"))
        self.assertNotEqual(r.code, 0)
        self.assertIn("F-0099", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_the_one_pending_failure_is_taken_when_no_id_is_given(self):  # #67
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok("node --test")  # no offer: not a similar command
        r = self.s.add(failure_lesson(from_failure=None))
        self.assertEqual(r.code, 0, r)
        text = self.project.lesson_files()[0].read_text()
        self.assertIn("F-0001", text)
        self.assertNotIn('"lesson": null', (self.project.store / "failures.json").read_text())

    def test_two_pending_failures_are_listed_not_guessed(self):  # #67
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_failed("npm test --silent", "Exit code 1\nnpm error Missing script: \"test\"\nother")
        r = self.s.add(failure_lesson(from_failure=None))
        self.assertNotEqual(r.code, 0)
        self.assertIn("F-0001", r.err)
        self.assertIn("F-0002", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_scope_that_matches_no_pending_failure_is_refused_plainly(self):  # #67
        self.s.bash_failed("npm test", NPM_ERR)
        r = self.s.add(failure_lesson(from_failure=None, scope={"commands": ["^yarn "]}))
        self.assertNotEqual(r.code, 0)
        self.assertIn("No failed command of this session", r.err)
        self.assertNotIn("from_failure\": \"F-", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_failure_with_a_lesson_or_from_another_session_is_not_taken(self):  # #67
        self.s.bash_failed("npm test", NPM_ERR)
        self.assertEqual(self.s.add(failure_lesson()).code, 0)  # F-0001 now has a lesson
        r = self.s.add(failure_lesson(from_failure=None, rule="Another rule about npm test."))
        self.assertNotEqual(r.code, 0)
        s2 = Session(self.project)
        s2.start()
        s2.say("go")
        s2.bash_failed("npm run build", NPM_ERR)  # F-0002: a failure without a lesson, in another session
        r = self.s.add(failure_lesson(from_failure=None, rule="Third rule.", scope={"commands": ["^npm run build"]}))
        self.assertNotEqual(r.code, 0)
        self.assertNotIn('"lesson": null', (self.project.store / "failures.json").read_text().split("F-0002")[0])
        self.assertIn('"lesson": null', (self.project.store / "failures.json").read_text().split("F-0002")[1])

    def test_a_covered_failure_is_not_proposed_again(self):
        self.fail_then_fix()
        self.s.add(failure_lesson())
        s2 = Session(self.project)
        s2.start()
        s2.say("go")
        r = s2.bash_failed("npm test", NPM_ERR)
        ctx = r.context()
        self.assertIn("Run the tests with pnpm vitest run", ctx)  # the lesson
        self.assertNotIn("from_failure", ctx)                      # no new proposal

    def test_recording_it_does_not_settle_the_persons_turn(self):
        self.s2 = Session(self.project)
        self.s2.start()
        self.s2.say("from now on never use npm here, always use pnpm")
        self.s2.bash_failed("npm test", NPM_ERR)
        self.s2.bash_ok(VITEST)
        self.s2.add(failure_lesson())
        self.assertIsNone(self.project.turn()["recorded"])

    def test_a_user_correction_after_a_failure_names_the_failure_in_the_nudge(self):
        self.s.bash_failed("npm test", NPM_ERR)
        r = self.s.say("no, run the tests with pnpm vitest run, not npm test")
        ctx = r.context()
        self.assertIn("F-0001", ctx)
        self.assertIn("npm test", ctx)
        self.assertIn("from_failure", ctx)
        self.assertEqual(self.s.add({
            "rule": "Run the tests with pnpm vitest run, not npm test.", "why": "There is no npm test script.",
            "source": {"by": "user", "words": "run the tests with pnpm vitest run"},
            "scope": {"commands": ["^npm test( |$)"]}, "from_failure": "F-0001"}).code, 0)
        self.assertEqual(self.project.turn()["recorded"], "add")  # the person's remark was dealt with

    def test_a_correction_with_no_failure_before_it_gets_the_plain_nudge(self):
        ctx = self.s.say("no, run the tests with pnpm vitest run, not npm test").context()
        self.assertNotIn("from_failure", ctx)


class ShownNextToTheError(FailureTest):
    def setUp(self):
        super().setUp()
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        self.assertEqual(self.s.add(failure_lesson()).code, 0)

    def new_session(self):
        s = Session(self.project)
        s.start()
        s.say("run the tests")
        return s

    def test_a_later_failure_of_a_covered_command_shows_the_lesson(self):
        r = self.new_session().bash_failed("cd app && npm test -- --watch", NPM_ERR)
        ctx = r.context()
        self.assertIsNotNone(ctx, r)
        self.assertEqual(json.loads(r.out)["hookSpecificOutput"]["hookEventName"], "PostToolUseFailure")
        self.assertIn("Run the tests with pnpm vitest run, not npm test.", ctx)
        self.assertIn("L-0001", ctx)

    def test_a_failure_of_another_command_shows_nothing(self):
        self.assertEqual(self.new_session().bash_failed("make build", "Exit code 2\nno rule").out, "")

    def test_the_lesson_is_not_always_on(self):
        self.assertNotIn("Run the tests with pnpm vitest run", Session(self.project).start().context())

    def test_the_lesson_is_shown_again_at_each_failure(self):
        s = self.new_session()
        self.assertIn("pnpm vitest run", s.bash_failed("npm test", NPM_ERR).context())
        self.assertIn("pnpm vitest run", s.bash_failed("npm test", NPM_ERR).context())

    def test_a_gate_mode_lesson_is_refused_before_the_command_and_the_retry_is_allowed(self):
        self.project.set_mode("L-0001", "gate")
        s = self.new_session()
        what, reason = decision(s.pre_bash("npm test"))
        self.assertEqual(what, "deny")
        self.assertIn("Run the tests with pnpm vitest run", reason)
        self.assertRegex(reason, r"(?i)retry.*allowed|allowed.*retry")
        again = s.pre_bash("npm test")
        self.assertEqual((again.code, again.out), (0, ""))

    def test_a_reminder_lesson_does_not_refuse_the_command(self):
        self.assertEqual(self.new_session().pre_bash("npm test").out, "")

    def test_a_gated_lesson_does_not_refuse_other_commands(self):
        self.project.set_mode("L-0001", "gate")
        self.assertEqual(self.new_session().pre_bash("pnpm vitest run").out, "")

    def test_nsit_commands_are_never_gated(self):
        self.project.set_mode("L-0001", "gate")
        r = self.new_session().pre_bash("nsit list")
        self.assertEqual(decision(r)[0], "allow")


NODE_ERR = "Exit code 1\nError: Cannot find module '/app/test'"
NODE_TEST = failure_lesson(rule="Run tests with `node --test` (no directory argument).",
                           why="`node --test test/` fails on this Node version.",
                           scope={"commands": ["^node --test test/?"]})


class ShownTheFirstTimeTheCommandRuns(FailureTest):
    """Issue #66: a remind lesson for a command comes up the first time a matching command runs in a session,
    also when the command exits 0 (`| tail` hides the failure), and again next to every error."""

    def setUp(self):
        super().setUp()
        self.s.bash_failed("node --test test/", NODE_ERR)
        self.s.bash_ok("node --test")
        self.assertEqual(self.s.add(NODE_TEST).code, 0)
        self.s = Session(self.project)
        self.s.start()
        self.s.say("run the tests")

    def test_a_matching_command_that_exits_0_shows_the_lesson(self):
        r = self.s.bash_ok("node --test test/ 2>&1 | tail -8")
        ctx = r.context()
        self.assertIsNotNone(ctx, r)
        self.assertEqual(r.json()["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("L-0001", ctx)
        self.assertIn("no directory argument", ctx)

    def test_a_second_matching_command_in_the_session_shows_nothing(self):
        self.s.bash_ok("node --test test/ 2>&1 | tail -8")
        self.assertEqual(self.s.bash_ok("node --test test/unit 2>&1 | tail -3").out, "")

    def test_a_later_failure_still_shows_it_next_to_the_error(self):
        self.s.bash_ok("node --test test/ 2>&1 | tail -8")
        self.assertIn("no directory argument", self.s.bash_failed("node --test test/", NODE_ERR).context())

    def test_shown_next_to_a_first_failure_it_is_not_shown_again_when_the_command_works(self):
        self.assertIn("no directory argument", self.s.bash_failed("node --test test/", NODE_ERR).context())
        self.assertEqual(self.s.bash_ok("node --test test/ 2>&1 | tail -8").out, "")

    def test_a_new_session_shows_it_again(self):
        self.s.bash_ok("node --test test/ 2>&1 | tail -8")
        s = Session(self.project)
        s.start()
        s.say("run the tests")
        self.assertIn("no directory argument", s.bash_ok("node --test test/ 2>&1 | tail -8").context())

    def test_a_command_that_breaks_it_names_it_once(self):
        ctx = self.s.bash_ok("node --test test/").context()
        self.assertIn("breaks", ctx)
        self.assertEqual(ctx.count("L-0001"), 1, ctx)

    def test_another_command_shows_nothing(self):
        self.assertEqual(self.s.bash_ok("npm run lint").out, "")

    def test_a_gate_lesson_refused_before_the_command_is_not_shown_again_after_it(self):
        self.project.set_mode("L-0001", "gate")
        self.assertEqual(decision(self.s.pre_bash("node --test test/ | tail -8"))[0], "deny")
        self.assertEqual(self.s.pre_bash("node --test test/ | tail -8").out, "")
        ctx = self.s.bash_ok("node --test test/ | tail -8").context() or ""
        self.assertNotIn("command you just ran", ctx)
        self.assertLessEqual(ctx.count("L-0001"), 1, ctx)


class NothingSecretIsKept(FailureTest):
    TOKEN = "ghp" + "_" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ" + "x1y2z3"

    def test_error_output_with_a_secret_is_redacted_in_everything_kept(self):
        url = "https://" + "deploy:" + self.TOKEN + "@git.example.com/x.git"  # pieces: ./check scans this file
        command = f"DB_PASSWORD=hunter2hunter2 git push {url}"
        error = f"Exit code 1\nfatal: could not read from {url}\nDB_PASSWORD=hunter2hunter2"
        self.s.bash_failed(command, error)
        s2 = Session(self.project)
        s2.start()
        r = s2.bash_failed(command, error)
        r2 = s2.bash_ok("git push origin main")
        s2.add(failure_lesson(from_failure="F-0002", scope={"commands": ["^git push"]}))
        self.assertEqual(len(self.project.lesson_files()), 1)
        everything = self.kept() + (r.out or "") + (r2.out or "")
        for secret in ("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", "hunter2hunter2"):
            self.assertNotIn(secret, everything)
        self.assertIn("[REDACTED", everything)

    def test_a_secret_in_a_failure_lesson_scope_is_refused(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        r = self.s.add(failure_lesson(scope={"commands": ["curl -H 'Bear" + "er Ab3dE5gH7jK9mN1pQ3sT5vW7yZx1y2z3'"]}))
        self.assertNotEqual(r.code, 0)
        self.assertNotIn("Ab3dE5gH7jK9mN1pQ3sT5vW7yZ", r.err)

    def test_the_failures_are_per_person_and_not_committed(self):
        self.s.bash_failed("npm test", NPM_ERR)
        for f in self.project.store.rglob("failures*"):
            self.assertTrue(self.project.git_ignored(str(f.relative_to(self.project.root))), f)


class ReviewFindings(FailureTest):
    """What the review of #13 found: each was a way to be wrong with a plausible command."""

    def test_a_secret_cut_by_the_length_limits_is_still_redacted(self):
        secret = "ghp" + "_" + "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ" + "x1y2z3"
        command = "echo " + "a" * 385 + " " + secret                   # the token starts just before the 400 limit
        error = "Exit code 1\nfatal: " + "b" * 280 + " " + secret      # and just before the 300 one
        self.s.bash_failed(command, error)
        kept = self.kept()
        self.assertNotIn("Ab3dE5gH7j", kept)
        self.assertNotIn("ghp" + "_", kept)

    def test_a_listing_or_a_cd_is_not_a_fix(self):
        self.s.bash_failed("cd app && npm test", NPM_ERR)
        for command in ("cd app && ls", "cat test.log", "grep -r test src"):
            with self.subTest(command=command):
                self.assertIsNone(self.s.bash_ok(command).context())

    def test_the_hint_names_the_command_that_did_the_work(self):
        self.s.bash_failed("cd app && FOO=1 sudo npm run build -- --watch", NPM_ERR)
        ctx = self.s.bash_ok("cd app && npm run build").context()
        self.assertIn('"^npm run build( |$)"', ctx)

    def test_a_lesson_whose_scope_misses_the_failing_command_is_refused(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        r = self.s.add(failure_lesson(scope={"commands": ["^yarn "]}))
        self.assertNotEqual(r.code, 0)
        self.assertIn("match `npm test`", r.err)
        self.assertEqual(self.project.lesson_files(), [])

    def test_a_scope_covers_the_command_behind_env_assignments_and_cd(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        self.s.add(failure_lesson())
        s2 = Session(self.project)
        s2.start()
        for command in ("FOO=1 npm test", "cd app && npm test", "sudo npm test -- --watch"):
            with self.subTest(command=command):
                self.assertIn("pnpm vitest run", s2.bash_failed(command, NPM_ERR).context())

    def test_a_separator_inside_quotes_does_not_start_another_command(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        self.s.add(failure_lesson())
        self.project.set_mode("L-0001", "gate")
        s2 = Session(self.project)
        s2.start()
        self.assertEqual(s2.pre_bash('git commit -m "docs: npm test; notes"').out, "")
        self.assertEqual(decision(s2.pre_bash("git status && npm test"))[0], "deny")

    def test_a_correction_lesson_with_a_failure_is_not_always_on_either(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.say("no, run the tests with pnpm vitest run, not npm test")
        self.s.add({"rule": "Run the tests with pnpm vitest run, not npm test.", "why": "There is no npm test script.",
                    "source": {"by": "user", "words": "run the tests with pnpm vitest run"},
                    "scope": {"commands": ["^npm test( |$)"]}, "from_failure": "F-0001"})
        self.assertNotIn("pnpm vitest run", Session(self.project).start().context())

    def test_a_failure_with_a_lesson_is_not_offered_again_when_the_person_speaks(self):
        self.s.bash_failed("npm test", NPM_ERR)
        self.s.bash_ok(VITEST)
        self.s.add(failure_lesson())
        self.assertNotIn("from_failure", self.s.say("no, that is wrong, we do it the other way").context() or "")


class ASuccessOnlyLooks(FailureTest):
    """Issue #22: checking whether a successful command fixed a failure reads failures.json; it writes only on a fix."""

    def test_a_success_with_no_failure_on_record_creates_no_failure_files(self):
        r = self.s.bash_ok("ls")
        self.assertEqual(r.code, 0, r)
        self.assertFalse((self.project.store / "failures.json").exists())
        self.assertFalse((self.project.store / "failures.lock").exists())

    def test_an_unrelated_success_after_a_failure_leaves_failures_json_untouched(self):
        self.s.bash_failed("npm test", NPM_ERR)
        kept = self.project.store / "failures.json"
        before = kept.read_bytes()
        old = 1_000_000_000  # an old time, so a rewrite can't land on the same one
        os.utime(kept, ns=(old, old))
        r = self.s.bash_ok("git status")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kept.read_bytes(), before)
        self.assertEqual(kept.stat().st_mtime_ns, old)


class Plumbing(unittest.TestCase):
    def test_the_hooks_listen_to_bash_results(self):
        from harness import PLUGIN
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertIn("Bash", hooks["PostToolUse"][0]["matcher"])
        self.assertEqual(hooks["PostToolUseFailure"][0]["matcher"], "Bash")
        self.assertIn("nsit-hook", hooks["PostToolUseFailure"][0]["hooks"][0]["command"])


if __name__ == "__main__":
    unittest.main()
