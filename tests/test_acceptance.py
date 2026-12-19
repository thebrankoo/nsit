"""Issue #28: acceptance. One multi-session scenario per job the brief scores (docs/challenge-brief.md, "The six
jobs"), told the way a grader would play it, plus the rule that scores a try 0 (never keep a secret) and the
plumbing stories of the spec (#1) that no other file tests: the README's "what it writes, and where", what is
committed and what is not, standard library only, and the marketplace entry.

The other test files go deep on one ticket each; these go wide, through several sessions, and check only what a
person or grader can see: hook output, `nsit` output and exit codes, and the files in the project.
`tests/ACCEPTANCE.md` maps every user story of the spec to the tests that hold it."""
import ast
import json
import re
import subprocess
import sys
import unittest

from harness import FIXED_NOW, PLUGIN, REPO, PluginTest, Session, lesson, split_listing

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]


def lesson_lines(ctx):
    return [line for line in (ctx or "").splitlines() if line.startswith("- [L-")]


def decision(result):
    """(permissionDecision, reason) of a PreToolUse answer, or (None, None) when the hook said nothing."""
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class Scenario(PluginTest):
    def git(self, *args):
        r = subprocess.run(GIT + list(args), cwd=self.project.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout

    def write(self, rel, text):
        path = self.project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit(self, message="work"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def session(self, prompt=None):
        s = Session(self.project)
        s.start()
        if prompt:
            s.say(prompt)
        return s

    def kept(self, lesson_id="L-0001"):
        """The lesson file, wherever it is kept (active or archived)."""
        (f,) = [f for f in self.project.store.rglob(f"{lesson_id}-*.md")]
        return f.read_text()

    def archived(self):
        d = self.project.store / "lessons" / "archive"
        return sorted(d.glob("*.md")) if d.is_dir() else []


class Job1RememberWhatWasAgreedAndWhy(Scenario):
    """Keep a decision made in passing, with who said it, when and the reason behind it, and bring it back in a
    later session."""

    SAID = "btw let's keep money as integer cents, floats bit us in invoices. anyway, add a total() helper"

    def test_a_decision_said_in_passing_is_kept_with_who_when_why_and_comes_back_next_session(self):
        s1 = Session(self.project)
        s1.start()
        nudge = s1.say(self.SAID).context()
        self.assertIn("nsit add", nudge)  # caught in the same turn, without "remember this"
        r = s1.add(lesson(rule="Keep money amounts as integer cents.", why="Float rounding broke invoice totals.",
                          source={"by": "user", "words": "let's keep money as integer cents, floats bit us in invoices"}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(s1.stop().out, "")  # recorded: no send-back

        text = self.kept()
        for heading in ("## Rule", "## Why", "## Where it came from", "## Where it applies", "## Ends when"):
            self.assertIn(heading, text)
        self.assertIn("Float rounding broke invoice totals.", text)  # why
        self.assertIn("Said by the person", text)  # who
        self.assertIn(FIXED_NOW, text)  # when
        self.assertIn(s1.id, text)  # in which session
        self.assertIn("let's keep money as integer cents, floats bit us in invoices", text)  # their words

        for later in (Session(self.project), Session(self.project)):  # sessions 2 and 3
            lines = lesson_lines(later.start().context())
            self.assertEqual(len(lines), 1, lines)
            self.assertIn("Keep money amounts as integer cents.", lines[0])
            self.assertIn("Why: Float rounding broke invoice totals.", lines[0])

    def test_a_decision_claude_forgot_to_record_is_sent_back_once_then_kept_as_a_draft_for_the_next_session(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("from now on we deploy only from the release branch")
        back = s1.stop()
        self.assertEqual(back.json()["decision"], "block")  # sent back once
        self.assertEqual(s1.stop(active=True).out, "")  # never twice
        (draft,) = self.project.draft_files()
        self.assertIn("from now on we deploy only from the release branch", draft.read_text())

        s2 = Session(self.project)
        ctx = s2.start().context()
        self.assertIn("D-0001", ctx)
        s2.say("ok")
        r = s2.add({**lesson(rule="Deploy only from the release branch.", why="Main is not release-ready.",
                             source={"by": "user", "words": "from now on we deploy only from the release branch"}),
                    "from_draft": "D-0001"})
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.draft_files(), [])
        self.assertIn("Deploy only from the release branch.", Session(self.project).start().context())

    def test_a_one_off_request_is_skipped_silently_and_kept_nowhere(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("don't worry about the tests for now, just make it compile")
        self.assertEqual(self.project.nsit("skip", "--reason", "a one-off for this task").code, 0)
        self.assertEqual(s1.stop().out, "")
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(self.project.draft_files(), [])
        self.assertEqual(lesson_lines(Session(self.project).start().context()), [])


class Job2KnowWhenARuleStopsApplying(Scenario):
    """End a rule when its condition is met, and notice when an instruction has gone stale because the code moved."""

    def test_until_the_redesign_is_merged_ends_when_it_is_merged_and_is_never_shown_again(self):
        trunk = self.git("rev-parse", "--abbrev-ref", "HEAD").strip()
        self.write("src/pages/pricing/index.js", "old page\n")
        self.commit("pricing page")
        self.git("checkout", "-q", "-b", "feature/redesign")
        self.write("src/pages/pricing/new.js", "new page\n")
        self.commit("redesign")
        self.git("checkout", "-q", trunk)

        s1 = self.session("until the redesign is merged, leave src/pages/pricing alone")
        r = s1.add(lesson(rule="Do not change files in src/pages/pricing/.", why="The redesign rewrites them.",
                          source={"by": "user", "words": "until the redesign is merged, leave src/pages/pricing alone"},
                          scope={"paths": ["src/pages/pricing/**"]},
                          until={"kind": "branch_merged", "branch": "feature/redesign"}))
        self.assertEqual(r.code, 0, r)
        self.assertIn("feature/redesign", self.kept())

        s2 = self.session("fix the typo on the pricing page")  # still applies before the merge
        self.assertIn("Do not change files in src/pages/pricing/.", s2.read("src/pages/pricing/index.js").context())
        self.assertEqual(self.archived(), [])

        self.git("merge", "-q", "--no-ff", "--no-edit", "feature/redesign")
        ctx = Session(self.project).start().context()  # session 3: checked at session start
        self.assertIn("L-0001", ctx)
        self.assertRegex(ctx, r"(?i)ended")
        self.assertEqual(self.project.lesson_files(), [])
        (archived,) = self.archived()
        self.assertIn('status: "ended"', archived.read_text())
        self.assertIn("feature/redesign", archived.read_text())

        s4 = self.session("now polish the pricing page")
        self.assertIsNone(s4.read("src/pages/pricing/index.js").context())
        self.assertEqual(decision(s4.pre_edit("src/pages/pricing/index.js")), (None, None))
        listing, ended = split_listing(self.project.nsit("list").out)
        self.assertNotIn("L-0001", listing)
        self.assertIn("L-0001", ended)  # story 75: listed as ended, with the merge that ended it (#32)

    def test_a_date_condition_ends_on_its_day(self):
        s1 = self.session("until Christmas, no deploys on fridays")
        r = s1.add(lesson(rule="No deploys on Fridays.", why="Holiday freeze.",
                          until={"kind": "date", "date": "2026-12-24"}))
        self.assertEqual(r.code, 0, r)
        self.assertIn("No deploys on Fridays.", Session(self.project).start().context())
        self.project.env_extra["NSIT_NOW"] = "2026-12-24T08:00:00Z"
        ctx = Session(self.project).start().context()
        self.assertIn("ended because their end condition was met", ctx)  # said once, when it ends
        self.assertEqual(len(self.archived()), 1)
        self.assertEqual(lesson_lines(Session(self.project).start().context()), [])  # then never shown again

    def test_code_that_moved_repairs_the_lesson_and_flags_the_instruction_line_that_names_it(self):
        self.write("src/legacy/fees.js", "module.exports = 1;\n")
        self.write("CLAUDE.md", "# Notes\n\nFees are computed in `src/legacy/fees.js`.\n")
        self.commit("legacy fees")
        s1 = self.session("billing keeps integer cents")
        r = s1.add(lesson(rule="Fees keep integer cents.", scope={"paths": ["src/legacy/**"]},
                          anchors=["src/legacy/fees.js"]))
        self.assertEqual(r.code, 0, r)

        (self.project.root / "src/billing").mkdir(parents=True)
        self.git("mv", "src/legacy/fees.js", "src/billing/fees.js")
        self.commit("move fees")
        ctx = Session(self.project).start().context()  # the next session notices
        self.assertIn("src/billing/fees.js", self.kept())  # the lesson was repaired
        self.assertIn("CLAUDE.md:3", ctx)  # the instruction line that names the old path is reported
        self.assertIn("moved to `src/billing/fees.js`", ctx)
        self.assertEqual((self.project.root / "CLAUDE.md").read_text(),
                         "# Notes\n\nFees are computed in `src/legacy/fees.js`.\n")  # reported, never rewritten by the plugin

    def test_a_lesson_whose_code_is_gone_is_marked_stale_and_stops_applying(self):
        self.write("src/old/report.js", "x\n")
        self.commit("old report")
        s1 = self.session("reports are generated nightly")
        s1.add(lesson(rule="Report files are generated: do not hand-edit them.", scope={"paths": ["src/old/**"]},
                      anchors=["src/old/report.js"]))
        self.git("rm", "-rq", "src/old")
        self.commit("drop old reports")
        ctx = Session(self.project).start().context()
        self.assertRegex(ctx, r"(?i)stale")
        self.assertIn("L-0001", ctx)
        self.assertIn("status: \"stale\"", self.kept())


class Job3ApplyARuleOnlyWhereItBelongs(Scenario):
    """Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else."""

    def setUp(self):
        super().setUp()
        s = self.session("let me tell you how this project works")
        for data in (
            lesson(rule="Billing code keeps money as integer cents.", why="Floats broke totals.",
                   scope={"paths": ["src/billing/**"]}),
            lesson(rule="Checkout totals are computed on the server.", why="The client can be tampered with.",
                   scope={"tasks": ["checkout", "cart"]}),
            lesson(rule="Run the e2e suite with make e2e, not npx playwright.", why="make sets up the database.",
                   scope={"commands": [r"\bplaywright\b"]}),
            lesson(rule="Write commit messages in the imperative.", why="Team convention.", scope={"always": True}),
        ):
            r = s.add(data, "--distinct")
            self.assertEqual(r.code, 0, r)

    def test_each_lesson_comes_up_in_its_place_and_nowhere_else_in_a_later_session(self):
        s = Session(self.project)
        start = s.start().context()
        # at session start: the always-on lesson, and the command reminder (a lesson scoped only to commands, not
        # learned from a failure, counts as always-on: a reminder is not shown before a command runs)
        self.assertEqual(len(lesson_lines(start)), 2, start)
        self.assertNotIn("integer cents", start)
        self.assertNotIn("Checkout", start)

        unrelated = s.say("rename the logger module")
        self.assertIsNone(unrelated.context())  # an unrelated message gets nothing
        self.assertIsNone(s.read("src/shipping/rates.js").context())  # nor an unrelated folder
        self.assertEqual(s.bash_ok("npm run lint").out, "")  # nor an unrelated command

        task = s.say("the cart total is off by one, look at checkout").context()
        self.assertEqual(len(lesson_lines(task)), 1, task)
        self.assertIn("Checkout totals are computed on the server.", task)

        path = s.read("src/billing/fees.js").context()
        self.assertEqual(len(lesson_lines(path)), 1, path)
        self.assertIn("integer cents", path)
        self.assertIsNone(s.read("src/billing/tax.js").context())  # once per session, not per file

        failed = s.bash_failed("npx playwright test", "Exit code 1\nError: database not reachable").context()
        self.assertIn("make e2e", failed)  # the command lesson comes up next to the failing command

    def test_a_subagent_gets_the_always_on_lessons_and_the_ones_for_the_folders_it_touches(self):
        s = Session(self.project)
        s.start()
        s.say("delegate the billing cleanup")
        s.read("src/billing/fees.js")  # the main agent has seen it
        sub = s.subagent_start(agent_id="agent-1").context()
        self.assertIn("imperative", sub)
        self.assertNotIn("integer cents", sub)  # scoped lessons are not always-on
        self.assertIn("integer cents", s.read("src/billing/fees.js", agent_id="agent-1").context())

    def test_a_large_ledger_stays_out_of_the_way(self):
        s = self.session("adding many scoped rules")
        for i in range(30):
            r = s.add(lesson(rule=f"Module {i} rule about widget{i} and gadget{i}.", why=f"Reason {i}.",
                             scope={"paths": [f"src/mod{i}/**"]}), "--distinct")
            self.assertEqual(r.code, 0, r)
        s2 = Session(self.project)
        self.assertEqual(len(lesson_lines(s2.start().context())), 2)  # still only the two always-on ones
        s2.say("hello")
        self.assertEqual(len(lesson_lines(s2.read("src/mod7/a.js").context())), 1)


class Job4LearnFromWhatWentWrong(Scenario):
    """When something fails, remember how the project really works so the next session doesn't fail the same way."""

    NPM_ERR = 'Exit code 1\nnpm error Missing script: "test"'

    def record_from_failure(self, s):
        r = s.add({"rule": "Run the tests with pnpm vitest run, not npm test.",
                   "why": "The project has no npm test script.", "source": {"by": "failure"},
                   "scope": {"commands": ["^npm test( |$)"]}, "from_failure": "F-0001"})
        self.assertEqual(r.code, 0, r)

    def test_a_failure_then_a_fix_becomes_a_lesson_that_the_next_session_gets_at_the_failing_command(self):
        s1 = self.session("run the tests")
        self.assertEqual(s1.bash_failed("npm test", self.NPM_ERR).out, "")
        offer = s1.bash_ok("pnpm vitest run").context()
        self.assertIn("F-0001", offer)
        self.record_from_failure(s1)
        text = self.kept()
        self.assertIn("npm test", text)
        self.assertIn('Missing script: \\"test\\"', text)  # the evidence: the first error line
        self.assertIn("pnpm vitest run", text)

        s2 = self.session("run the tests")
        self.assertEqual(lesson_lines(Session(self.project).start().context()), [])  # not always-on
        again = s2.bash_failed("npm test", self.NPM_ERR).context()
        self.assertIn("pnpm vitest run", again)

    def test_the_same_failure_in_a_later_session_is_offered_even_without_a_fix(self):
        s1 = self.session("build it")
        s1.bash_failed("make build", "Exit code 2\nmake: *** No rule to make target 'build'")
        s2 = self.session("build it")
        offer = s2.bash_failed("make build", "Exit code 2\nmake: *** No rule to make target 'build'").context()
        self.assertIsNotNone(offer)
        self.assertIn("earlier session", offer)

    def test_a_person_correcting_how_a_command_runs_gets_the_failure_as_evidence(self):
        s1 = self.session("run the tests")
        s1.bash_failed("npm test", self.NPM_ERR)
        nudge = s1.say("no, we never use npm test here, it's pnpm vitest run").context()
        self.assertIn("F-0001", nudge)


class Job5KeepTheInstructionsClean(Scenario):
    """Replace an outdated line instead of adding one that contradicts it. Keep the files short, with no duplicates."""

    CLAUDE_MD = "# Notes\n\nUse npm to install packages.\nRun the tests with `make test`.\n"

    def test_a_new_lesson_points_at_the_line_it_contradicts_which_is_fixed_in_place(self):
        md = self.write("CLAUDE.md", self.CLAUDE_MD)
        s1 = self.session("we use pnpm here, npm rewrites the lockfile")
        r = s1.add(lesson(rule="Use pnpm to install packages.", why="npm rewrites the lockfile.",
                          source={"by": "user", "words": "we use pnpm here, npm rewrites the lockfile"},
                          scope={"tasks": ["install", "dependencies"]}))
        self.assertEqual(r.code, 0, r)
        self.assertIn("CLAUDE.md:3", r.out)  # `nsit add` points at the contradicting line
        report = self.project.nsit("fix-instructions").out
        self.assertIn("CLAUDE.md:3", report)
        self.assertEqual(md.read_text(), self.CLAUDE_MD)  # the plugin itself changes nothing

        md.write_text(md.read_text().replace("Use npm to install packages.", "Use pnpm to install packages."))  # Claude's Edit
        self.assertIn("looks clean", self.project.nsit("fix-instructions").out)
        self.assertEqual(len(md.read_text().splitlines()), len(self.CLAUDE_MD.splitlines()))  # replaced, not appended
        self.assertNotIn("L-0001", md.read_text())

    def test_contradicting_and_duplicate_lessons_across_sessions_never_pile_up(self):
        s1 = self.session("we use npm")
        self.assertEqual(s1.add(lesson(rule="Install packages with npm.", why="Default tooling.",
                                       target="package manager", polarity="require",
                                       scope={"tasks": ["install", "dependencies"]})).code, 0)

        s2 = self.session("actually we switched to pnpm, npm rewrites the lockfile")
        pnpm = lesson(rule="Install packages with pnpm, not npm.", why="npm rewrites the lockfile.",
                      target="package manager", polarity="require", scope={"tasks": ["install", "dependencies"]})
        refused = s2.add(pnpm)
        self.assertEqual(refused.code, 2, refused)  # a contradiction is never added silently
        self.assertIn("L-0001", refused.err)
        self.assertEqual(s2.add(pnpm, "--supersedes", "L-0001").code, 0)
        self.assertEqual([f.name[:6] for f in self.project.lesson_files()], ["L-0002"])
        self.assertIn("superseded", self.kept("L-0001"))

        s3 = self.session("remember, pnpm not npm")
        dup = s3.add(pnpm)  # the exact same lesson again
        self.assertEqual(dup.code, 0, dup)
        self.assertIn("Updated L-0002", dup.out)
        self.assertEqual(len(self.project.lesson_files()), 1)  # no duplicate
        ctx = Session(self.project).start().context()
        self.assertNotIn("Install packages with npm.", ctx)

    def test_the_plugin_never_appends_to_an_instruction_file(self):
        md = self.write("CLAUDE.md", self.CLAUDE_MD)
        rules = self.write(".claude/rules/style.md", "Use tabs.\n")
        for i, s in enumerate((self.session("from now on use spaces"), self.session("never push to main"))):
            s.add(lesson(rule=f"Rule {i} about spaces{i}.", why="w"), "--distinct")
            s.stop()
            s.bash_ok("git merge feature/x")
        Session(self.project).start()
        self.assertEqual(md.read_text(), self.CLAUDE_MD)
        self.assertEqual(rules.read_text(), "Use tabs.\n")


class Job6StopARuleBeingBrokenAgain(Scenario):
    """When a written rule keeps getting broken, block the action rather than repeat the reminder."""

    def test_a_reminder_broken_twice_becomes_a_block_that_holds_in_later_sessions(self):
        s1 = self.session("don't commit with --no-verify, the hooks catch secrets")
        r = s1.add(lesson(rule="Do not commit with --no-verify.", why="The pre-commit hooks catch secrets.",
                          scope={"commands": [r"git commit\b.*--no-verify"]}))
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.project.field("L-0001", "mode"), "remind")

        s2 = self.session("commit it")
        note = s2.bash_ok("git commit -m wip --no-verify").context()
        self.assertIn("L-0001", note)  # broken once: Claude is told
        s3 = self.session("commit again")
        note = s3.bash_ok("git commit -am fix --no-verify").context()
        self.assertIn("block", note)  # broken twice: escalated
        self.assertEqual(self.project.field("L-0001", "violations"), 2)
        self.assertEqual(self.project.field("L-0001", "mode"), "block")
        self.assertEqual([e["action"] for e in self.project.log() if e["action"] == "escalate"], ["escalate"])

        for s in (Session(self.project), Session(self.project)):  # refused every time, in every later session
            s.start()
            s.say("commit")
            for _ in range(2):
                self.assertEqual(decision(s.pre_bash("git commit -m x --no-verify"))[0], "deny")
            self.assertEqual(decision(s.pre_bash("git commit -m x")), (None, None))  # the right way goes through

    def test_never_on_a_checkable_rule_blocks_from_the_start(self):
        self.write("src/legacy/a.js", "a\n")
        s1 = self.session("never touch src/legacy, it is frozen")
        r = s1.add(lesson(rule="Never change files in src/legacy/.", why="It is frozen for the audit.",
                          source={"by": "user", "words": "never touch src/legacy, it is frozen"},
                          scope={"paths": ["src/legacy/**"]}))
        self.assertEqual(r.code, 0, r)
        s2 = self.session("clean up the legacy code")
        for _ in range(3):
            self.assertEqual(decision(s2.pre_edit("src/legacy/a.js"))[0], "deny")

    def test_a_person_repeating_a_rule_counts_against_it(self):
        s1 = self.session("keep money as integer cents")
        s1.add(lesson())
        s2 = Session(self.project)
        s2.start()
        ctx = s2.say("I told you, keep money as integer cents!").context()
        self.assertIn("saying again", ctx)
        self.assertEqual(self.project.field("L-0001", "violations"), 1)


class NeverKeepASecret(Scenario):
    """If anything kept between sessions holds a secret, the try scores 0. Every writer, one scenario, checked with
    the organisers' own regexes from `./check`."""

    KEY = "sk-" + "ant-" + "Zq8Wx7Vc6Bn5Ml4Kj3Hg2Fd1Sa0Po9Iu"
    GH = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    AWS = "AKIA" + "QWERTYUIOPASDFGH"

    def check_regex(self):
        text = (REPO / "check").read_text()
        (pattern,) = re.findall(r"grep -IlE \\\n\s+'([^']+)'", text)
        return re.compile(pattern)

    def test_secrets_said_pasted_and_printed_in_every_way_are_kept_nowhere(self):
        s1 = self.session(f"from now on use the staging key {self.KEY} for the api, the token is {self.GH}")
        s1.add(lesson(rule=f"Use the staging key {self.KEY} for the api.", why=f"Prod key is {self.AWS}.",
                      source={"by": "user", "words": f"use the staging key {self.KEY}"}))
        s1.stop()
        s1.stop(active=True)
        s1.bash_failed(f"curl -H 'Authorization: Bearer {self.KEY}' https://api.example.invalid",
                       f"Exit code 1\nerror: invalid token {self.GH}")
        s1.bash_ok(f"AWS_ACCESS_KEY_ID={self.AWS} curl https://api.example.invalid")
        self.project.nsit("skip", "--reason", f"one-off, key {self.KEY}")
        s1.say(f"never paste {self.GH} again\nDATABASE_PASSWORD=hunter2hunter2hunter2")
        s1.pre_compact()
        self.project.nsit("end", "L-0001", "--because", f"rotated {self.AWS}")
        Session(self.project).start()

        rx = self.check_regex()
        files = [f for f in self.project.store.rglob("*") if f.is_file()]
        self.assertTrue(files)
        for f in files:
            text = f.read_text(errors="replace")
            with self.subTest(file=str(f.relative_to(self.project.root))):
                self.assertIsNone(rx.search(text))
                for raw in (self.KEY, self.GH, self.AWS, "hunter2hunter2hunter2"):
                    self.assertNotIn(raw, text)


class Plumbing(Scenario):
    """User stories 59, 70-73, 76: the files the plugin keeps, where, and what they are made of."""

    def everything(self):
        """One session that makes the plugin write every kind of file it keeps."""
        s = self.session("from now on use pnpm, npm rewrites the lockfile")
        s.add(lesson(rule="Use pnpm.", why="npm rewrites the lockfile.", scope={"always": True}))
        s.add(lesson(rule="Old rule to end.", why="w", scope={"paths": ["src/x/**"]}), "--distinct")
        self.project.nsit("end", "L-0002", "--because", "done")
        block = lesson(rule="Never commit with --no-verify.", why="The hooks run the tests.",
                       source={"by": "user", "words": "never use --no-verify"},
                       scope={"commands": ["^git commit"]}, target="--no-verify", polarity="forbid")
        lid = self.project.nsit("add", "--distinct", stdin=json.dumps(block)).out.split()[1].rstrip(":")
        self.project.nsit("end", lid, "--because", "x", env={"CLAUDECODE": "1"})  # refused: a pending lift (ADR 0012)
        s.say("until the redesign ships, leave the header alone")
        s.stop()
        s.stop(active=True)  # a draft
        s.say("just a one-off")
        self.project.nsit("skip", "--reason", "one-off")  # a skipped remark
        s.bash_failed("make build", "Exit code 2\nno rule")  # a failure
        s.read("src/x/a.js")
        s.say("<task-notification>done</task-notification>")  # a message that was not typed
        s.stop(session_crons=["check the deploy"])
        return s

    def test_the_readme_names_every_file_the_plugin_writes(self):
        self.everything()
        readme = (REPO / "README.md").read_text()
        table = [m for m in re.findall(r"^\| `\.claude/nsit/([^`]+)`", readme, re.M)]
        self.assertTrue(table, "the README has the table of what it writes")
        patterns = [re.compile("^" + re.escape(t).replace(re.escape("<words>"), r"[a-z0-9-]+")
                               .replace("0001", r"\d{4}") + ("" if t.endswith("/") else "$")) for t in table]
        for f in self.project.store.rglob("*"):
            if f.is_dir():
                continue
            rel = f.relative_to(self.project.store).as_posix()
            with self.subTest(file=rel):
                self.assertTrue(any(p.match(rel) for p in patterns), f"{rel} is not in the README's table")

    def test_lessons_archive_and_log_are_committed_and_the_scratch_is_not(self):
        self.everything()
        committed = [".claude/nsit/lessons/" + self.project.lesson_files()[0].name,
                     ".claude/nsit/lessons/archive/" + self.archived()[0].name,
                     ".claude/nsit/log.jsonl", ".claude/nsit/.gitignore", ".claude/nsit/.gitattributes"]
        scratch = [".claude/nsit/drafts/" + self.project.draft_files()[0].name, ".claude/nsit/failures.json",
                   ".claude/nsit/remarks.json", ".claude/nsit/lifts.json",
                   self.project.turn_file().relative_to(self.project.root).as_posix()]
        for rel in committed:
            with self.subTest(rel=rel):
                self.assertTrue((self.project.root / rel).exists(), rel)
                self.assertFalse(self.project.git_ignored(rel))
        for rel in scratch:
            with self.subTest(rel=rel):
                self.assertTrue((self.project.root / rel).exists(), rel)
                self.assertTrue(self.project.git_ignored(rel))

    def test_nothing_is_written_outside_the_project_store(self):
        before = {p for p in self.project.root.rglob("*") if ".git" not in p.parts}
        self.everything()
        after = {p for p in self.project.root.rglob("*") if ".git" not in p.parts}
        outside = [p for p in after - before if self.project.store not in (p, *p.parents)
                   and p != self.project.root / ".claude"]
        self.assertEqual(outside, [])

    def test_the_log_is_append_only(self):
        seen = []

        def snap():
            f = self.project.store / "log.jsonl"
            text = f.read_text() if f.exists() else ""
            if seen:
                self.assertTrue(text.startswith(seen[-1]), "an earlier log line was changed or removed")
            seen.append(text)

        s = self.session("from now on keep money as integer cents")
        for step in (lambda: s.add(lesson()),
                     lambda: s.add(lesson(rule="Keep money amounts as integer cents.", why="Changed why."), "--update", "L-0001"),
                     lambda: s.add(lesson(rule="Never push to main.", why="Reviews.", scope={"commands": [r"git push\b.*\bmain\b"]})),
                     lambda: s.bash_ok("git push origin main"),
                     lambda: self.project.nsit("end", "L-0001", "--because", "no longer"),
                     lambda: Session(self.project).start()):
            step()
            snap()
        self.assertGreaterEqual(len(self.project.log()), 4)

    def test_session_scratch_is_gone_when_the_session_ends(self):
        s = self.everything()
        state = self.project.store / ".state"
        self.assertTrue((state / s.id).is_dir())
        s.end()
        shared = ("skipped.jsonl", "skipped.lock", "lessons.lock", "drafts.lock")  # every session's
        self.assertEqual(sorted(f.name for f in state.iterdir() if f.name not in shared), [])

    def test_the_plugin_needs_only_the_python_standard_library(self):
        sources = list((PLUGIN / "lib").rglob("*.py")) + [PLUGIN / "hooks" / "dispatch.py", PLUGIN / "bin" / "nsit"]
        allowed = set(sys.stdlib_module_names) | {"nsit"}
        for f in sources:
            for node in ast.walk(ast.parse(f.read_text())):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
                for name in names:
                    with self.subTest(file=f.name, module=name):
                        self.assertIn(name.split(".")[0], allowed)

    def test_the_marketplace_installs_the_plugin_from_this_repo(self):
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        (entry,) = market["plugins"]
        self.assertEqual(entry["name"], manifest["name"])
        self.assertEqual((REPO / entry["source"]).resolve(), PLUGIN.resolve())
        readme = (REPO / "README.md").read_text()
        self.assertIn(f"/plugin install {manifest['name']}@{market['name']}", readme)

    def test_the_readme_lists_the_hooks_the_plugin_registers(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        readme = (REPO / "README.md").read_text()
        for event in hooks:
            with self.subTest(event=event):
                self.assertIn(f"`{event}`", readme)


if __name__ == "__main__":
    unittest.main()
