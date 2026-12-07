"""Issue #6: a lesson comes up in the folder, task or moment it is meant for, and stays out everywhere else."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor

from harness import PluginTest, Session, lesson

BILLING = lesson(rule="Billing code keeps money as integer cents.", scope={"paths": ["src/billing/**"]})
CHECKOUT = lesson(rule="Checkout totals are computed on the server.", scope={"tasks": ["checkout", "cart"]})


def lesson_lines(ctx):
    return [l for l in (ctx or "").splitlines() if l.startswith("- [L-")]


class ScopedLessonTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def record(self, *lessons):
        for data in lessons:
            r = self.s.add(data, "--distinct")
            self.assertEqual(r.code, 0, r)


class PathScope(ScopedLessonTest):
    def test_injected_after_a_read_in_the_folder(self):
        self.record(BILLING)
        r = self.s.read("src/billing/fees.js")
        self.assertEqual(r.code, 0, r)
        out = r.json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        self.assertEqual(len(lesson_lines(out["additionalContext"])), 1, out)
        self.assertIn("Billing code keeps money as integer cents.", out["additionalContext"])

    def test_not_injected_after_a_read_elsewhere(self):
        self.record(BILLING)
        for rel in ("src/shipping/rates.js", "src/billing-old/x.js", "README.md", "billing/x.js"):
            with self.subTest(rel=rel):
                self.assertEqual(self.s.read(rel).out, "")

    def test_a_read_outside_the_project_is_ignored(self):
        self.record(lesson(rule="Everything under any billing folder.", scope={"paths": ["**/billing/**"]}))
        r = self.s.post_tool("Read", {"file_path": "/etc/billing/x.js"})
        self.assertEqual(r.out, "")

    def test_grep_and_glob_of_the_folder_inject_too(self):
        self.record(BILLING)
        self.assertIn("integer cents", self.s.grep("fee", path="src/billing").context())

        s2 = Session(self.project)
        s2.start()
        self.assertIn("integer cents", s2.glob("*.js", path="src/billing").context())

        s3 = Session(self.project)
        s3.start()
        self.assertIn("integer cents", s3.glob("src/billing/**/*.js").context())

        s4 = Session(self.project)
        s4.start()
        self.assertIn("integer cents", s4.grep("fee", glob="src/billing/**").context())

    def test_grep_and_glob_elsewhere_stay_silent(self):
        self.record(BILLING)
        self.assertEqual(self.s.grep("fee", path="src/shipping").out, "")
        self.assertEqual(self.s.grep("fee").out, "")  # the whole project is not "the billing folder"
        self.assertEqual(self.s.glob("**/*.js").out, "")
        self.assertEqual(self.s.glob("*.js", path="src").out, "")

    def test_other_tools_do_not_inject(self):
        self.record(BILLING)
        r = self.s.post_tool("Edit", {"file_path": str(self.project.root / "src/billing/fees.js"),
                                      "old_string": "a", "new_string": "b"})
        self.assertEqual(r.out, "")

    def test_glob_shapes(self):
        cases = [
            ("src/billing/*.js", "src/billing/fees.js", True),
            ("src/billing/*.js", "src/billing/deep/fees.js", False),
            ("src/**/fees.js", "src/fees.js", True),
            ("src/**/fees.js", "src/a/b/fees.js", True),
            ("*.sql", "db/migrations/001.sql", True),       # no slash: any folder
            ("*.sql", "db/migrations/001.txt", False),
            ("src/billing", "src/billing/fees.js", True),   # a plain folder name covers what is inside
            ("src/billing/", "src/billing/fees.js", True),
            ("src/billing", "src/billing2/fees.js", False),
            ("src/{a,b}/x.js", "src/b/x.js", True),
            ("src/?.js", "src/ab.js", False),
            ("package.json", "package.json", True),          # a bare name matches in any folder, like .gitignore
            ("package.json", "web/package.json", True),
            ("package.json", "web/mypackage.json", False),
            ("package.json", "web/package.json.bak", False),
            ("/package.json", "package.json", True),         # a leading / or ./ ties it to the project root
            ("/package.json", "web/package.json", False),
            ("./package.json", "package.json", True),
            ("./package.json", "web/package.json", False),
            ("migrations", "db/migrations/001.sql", True),   # a bare folder name too, with all inside it
            ("migrations/", "db/migrations/001.sql", True),
            ("src/billing", "lib/src/billing/x.js", False),  # a slash in the middle ties it to the root
        ]
        for pattern, rel, expected in cases:
            with self.subTest(pattern=pattern, rel=rel):
                project = type(self.project).make(self)
                s = Session(project)
                s.start()
                s.say("x")
                self.assertEqual(s.add(lesson(scope={"paths": [pattern]})).code, 0)
                self.assertEqual(bool(s.read(rel).context()), expected)

    def test_a_scoped_lesson_is_not_shown_at_session_start_or_for_unrelated_prompts(self):
        self.record(BILLING)
        self.assertEqual(self.s.say("anything at all").out, "")

    def test_lessons_that_are_not_active_are_never_injected(self):
        self.record(BILLING)
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace('status: "active"', 'status: "stale"', 1))
        self.assertEqual(self.s.read("src/billing/fees.js").out, "")


class TaskScope(ScopedLessonTest):
    def test_injected_for_a_message_with_its_keyword(self):
        self.record(CHECKOUT)
        r = self.s.say("add a discount line to the checkout page")
        out = r.json()["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "UserPromptSubmit")
        self.assertEqual(len(lesson_lines(out["additionalContext"])), 1, out)
        self.assertIn("Checkout totals are computed on the server.", out["additionalContext"])

    def test_any_of_its_keywords_will_do_and_case_does_not_matter(self):
        self.record(CHECKOUT)
        self.assertTrue(self.s.say("The CART is slow").context())

    def test_not_injected_for_a_message_without_it(self):
        self.record(CHECKOUT)
        self.assertEqual(self.s.say("rename the shipping helper").out, "")

    def test_whole_words_only(self):
        self.record(CHECKOUT)
        for prompt in ("draw a cartoon", "fix the checkouts page", "an apricart", "shopping_cart2"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.s.say(prompt).out, "")
        for prompt in ("fix the cart.", "(cart)", "the cart-total", "cart: broken"):
            with self.subTest(prompt=prompt):
                fresh = Session(self.project)  # a lesson is shown once per session
                fresh.start()
                self.assertTrue(fresh.say(prompt).context())

    def test_the_prompt_is_still_kept_for_recording(self):
        self.record(CHECKOUT)
        self.s.say("btw checkout is server side")
        self.assertEqual(self.project.nsit("list").code, 0)
        turn = json.loads((self.project.store / ".state" / "turn.json").read_text())
        self.assertEqual(turn["prompt"], "btw checkout is server side")

    def test_a_lesson_scoped_by_path_and_task_comes_for_either(self):
        self.record(lesson(rule="Fees are in cents.", scope={"paths": ["src/billing/**"], "tasks": ["fees", "invoice"]}))
        self.assertTrue(self.s.say("explain the invoice format").context())
        s2 = Session(self.project)
        s2.start()
        self.assertTrue(s2.read("src/billing/a.js").context())

    def test_keywords_are_lowercased_and_limited_to_two_to_five_single_words(self):
        r = self.s.add(lesson(scope={"tasks": ["Checkout", "CART"]}))
        self.assertEqual(r.code, 0, r)
        self.assertIn('"tasks": ["checkout", "cart"]', self.project.lesson_files()[0].read_text())

        for tasks in (["checkout"], ["a", "b", "c", "d", "e", "f"], ["check out", "cart"], ["checkout", ""]):
            with self.subTest(tasks=tasks):
                r = self.project.nsit("add", stdin=json.dumps(lesson(scope={"tasks": tasks})))
                self.assertNotEqual(r.code, 0, r)
                self.assertIn("tasks", r.err)
        self.assertEqual(len(self.project.lesson_files()), 1)


class Ranking(ScopedLessonTest):
    def six_billing_lessons(self):
        for i in range(1, 7):
            self.record(lesson(rule=f"Billing rule {i}.", scope={"paths": ["src/billing/**"]}))

    def test_six_matching_lessons_inject_five_in_mode_order(self):
        self.six_billing_lessons()
        self.project.set_mode("L-0005", "gate")
        self.project.set_mode("L-0003", "block")
        ctx = self.s.read("src/billing/fees.js").context()
        lines = lesson_lines(ctx)
        self.assertEqual([l.split("]")[0] for l in lines],
                         ["- [L-0003", "- [L-0005", "- [L-0001", "- [L-0002", "- [L-0004"], ctx)
        self.assertNotIn("L-0006", ctx)

    def test_the_one_left_out_comes_next_time(self):
        self.six_billing_lessons()
        self.s.read("src/billing/fees.js")
        again = self.s.read("src/billing/rates.js").context()
        self.assertEqual([l.split("]")[0] for l in lesson_lines(again)], ["- [L-0006"])
        self.assertEqual(self.s.read("src/billing/more.js").out, "")

    def test_one_short_line_each(self):
        self.record(lesson(rule="R" * 290 + ".", scope={"paths": ["src/billing/**"]}))
        ctx = self.s.read("src/billing/fees.js").context()
        (line,) = lesson_lines(ctx)
        self.assertLessEqual(len(line), 160)
        self.assertLessEqual(len(ctx.splitlines()), 2, ctx)

    def test_path_and_task_lessons_share_the_cap_of_five_per_injection(self):
        for i in range(1, 8):
            self.record(lesson(rule=f"Cart rule {i}.", scope={"tasks": ["cart", "basket"]}))
        self.assertEqual(len(lesson_lines(self.s.say("fix the cart").context())), 5)


class ShownOnce(ScopedLessonTest):
    def test_not_twice_to_the_same_agent(self):
        self.record(BILLING)
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        self.assertEqual(self.s.read("src/billing/rates.js").out, "")
        self.assertEqual(self.s.grep("x", path="src/billing").out, "")

    def test_a_lesson_shown_to_the_main_agent_is_shown_again_to_a_subagent(self):
        self.record(BILLING)
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        first = self.s.read("src/billing/fees.js", agent_id="agent-a")
        self.assertIn("integer cents", first.context())
        self.assertEqual(self.s.read("src/billing/rates.js", agent_id="agent-a").out, "")
        # another subagent starts with an empty context of its own
        self.assertIn("integer cents", self.s.read("src/billing/fees.js", agent_id="agent-b").context())
        # and the main agent is not told again
        self.assertEqual(self.s.read("src/billing/fees.js").out, "")

    def test_a_subagent_first_does_not_use_up_the_main_agents_turn(self):
        self.record(BILLING)
        self.assertTrue(self.s.read("src/billing/fees.js", agent_id="agent-a").context())
        self.assertTrue(self.s.read("src/billing/fees.js").context())

    def test_shown_again_after_compaction(self):
        self.record(BILLING, CHECKOUT)
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        self.assertTrue(self.s.say("fix the cart").context())
        self.assertEqual(self.s.read("src/billing/fees.js").out, "")

        self.assertEqual(self.s.compact().code, 0)

        self.assertTrue(self.s.read("src/billing/fees.js").context())
        self.assertTrue(self.s.say("fix the cart again").context())

    def test_a_new_session_starts_from_nothing(self):
        self.record(BILLING)
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        s2 = Session(self.project)
        s2.start()
        self.assertTrue(s2.read("src/billing/fees.js").context())

    def test_the_record_is_session_scratch(self):
        self.record(BILLING)
        self.s.read("src/billing/fees.js")
        self.assertTrue(self.project.git_ignored(".claude/nsit/.state/shown.json"))

    def test_parallel_reads_show_it_once(self):
        # Claude reads a batch of files in parallel: the hooks run at the same time
        self.record(BILLING)
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda i: self.s.read(f"src/billing/f{i}.js"), range(8)))
        self.assertEqual([r.code for r in results], [0] * 8)
        self.assertEqual(sum(1 for r in results if r.context()), 1)

    def test_nothing_is_written_when_nothing_is_shown(self):
        self.record(BILLING)
        self.s.read("src/shipping/x.js")
        self.assertFalse((self.project.store / ".state" / "shown.json").exists())


class QuietWhenThereIsNothingToSay(PluginTest):
    def test_no_store_means_no_output_and_no_store(self):
        s = Session(self.project)
        r = s.read("src/billing/fees.js")
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))
        self.assertFalse(self.project.store.exists())
        r = s.say("fix the cart")
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))

    def test_odd_payloads_are_ignored(self):
        s = Session(self.project)
        s.start()
        s.say("x")
        s.add(BILLING)
        for tool, tool_input in (("Read", None), ("Read", "src/billing/x.js"), ("Read", {"file_path": 7}),
                                 ("Read", {}), ("Grep", {"path": ["a"]}), ("Glob", {"pattern": 3}),
                                 ("Glob", {"pattern": "src/billing/**", "path": 5})):
            with self.subTest(tool=tool, tool_input=tool_input):
                r = s.post_tool(tool, tool_input)
                self.assertEqual((r.code, r.out, r.err), (0, "", ""))

    def test_lesson_text_that_looks_like_a_secret_is_never_injected(self):
        s = Session(self.project)
        s.start()
        s.say("x")
        s.add(BILLING)
        path = self.project.lesson_files()[0]
        key = "sk-ant-" + "A1b2C3d4" * 4
        path.write_text(path.read_text().replace("integer cents", f"integer cents {key}", 1))
        ctx = s.read("src/billing/fees.js").context()
        self.assertNotIn(key, ctx or "")


class AlwaysOnWarning(PluginTest):
    def start_with(self, n):
        s = Session(self.project)
        s.start()
        s.say("rules")
        for i in range(n):
            self.assertEqual(s.add(lesson(rule=f"Rule number {i:02d}."), "--distinct").code, 0)
        return Session(self.project).start()

    def test_more_than_eight_always_on_lessons_warn_the_person(self):
        r = self.start_with(9)
        warning = r.json()["systemMessage"]
        self.assertIn("9 always-on lessons", warning)
        self.assertIn("paths or tasks", warning)

    def test_eight_or_fewer_do_not(self):
        r = self.start_with(8)
        self.assertNotIn("systemMessage", r.json())

    def test_scoped_lessons_do_not_count(self):
        s = Session(self.project)
        s.start()
        s.say("rules")
        for i in range(10):
            s.add(lesson(rule=f"Rule number {i:02d}.", scope={"paths": [f"src/m{i}/**"]}))
        self.assertNotIn("systemMessage", Session(self.project).start().json())


if __name__ == "__main__":
    unittest.main()
