"""Issue #7: the first in-scope edit of a gated lesson is refused once, with the lessons as the reason."""
import unittest
from concurrent.futures import ThreadPoolExecutor

from harness import PluginTest, Session, lesson

BILLING = lesson(rule="Billing code keeps money as integer cents.", scope={"paths": ["src/billing/**"]})
SHIPPING = lesson(rule="Shipping rates come from the carrier table.", scope={"paths": ["src/shipping/**"]})


def decision(result):
    """(permissionDecision, reason) of a PreToolUse answer, or (None, None) if the hook said nothing."""
    if not result.out.strip():
        return None, None
    out = result.json()["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse", out
    return out.get("permissionDecision"), out.get("permissionDecisionReason")


class GateTest(PluginTest):
    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("work on the project")

    def record(self, *lessons, mode="gate"):
        for data in lessons:
            self.assertEqual(self.s.add(data, "--distinct").code, 0)
        if mode != "remind":
            for f in self.project.lesson_files():
                self.project.set_mode("-".join(f.name.split("-")[:2]), mode)

    def existing(self, rel):
        path = self.project.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old\n")


class FirstEdit(GateTest):
    def test_the_first_edit_in_a_gated_scope_is_refused_with_the_lesson(self):
        self.record(BILLING)
        self.existing("src/billing/fees.js")
        r = self.s.pre_edit("src/billing/fees.js")
        self.assertEqual(r.code, 0, r)
        what, reason = decision(r)
        self.assertEqual(what, "deny")
        self.assertIn("Billing code keeps money as integer cents.", reason)
        self.assertIn("L-0001", reason)
        self.assertRegex(reason, r"(?i)retry.*allowed|allowed.*retry")

    def test_the_identical_retry_is_allowed(self):
        self.record(BILLING)
        self.existing("src/billing/fees.js")
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        again = self.s.pre_edit("src/billing/fees.js")
        self.assertEqual((again.code, again.out), (0, ""))

    def test_once_per_scope_not_once_per_file(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        self.assertEqual(self.s.pre_edit("src/billing/rates.js").out, "")
        self.assertEqual(self.s.pre_edit("src/billing/deep/x.js", tool="MultiEdit").out, "")

    def test_another_scope_has_its_own_first_edit(self):
        self.record(BILLING, SHIPPING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        what, reason = decision(self.s.pre_edit("src/shipping/rates.js"))
        self.assertEqual(what, "deny")
        self.assertIn("carrier table", reason)
        self.assertNotIn("integer cents", reason)

    def test_every_editing_tool_is_gated(self):
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            with self.subTest(tool=tool):
                project = type(self.project).make(self)
                s = Session(project)
                s.start()
                s.say("x")
                s.add(BILLING)
                project.set_mode("L-0001", "gate")
                rel = "src/billing/fees.ipynb" if tool == "NotebookEdit" else "src/billing/fees.js"
                (project.root / rel).parent.mkdir(parents=True)
                (project.root / rel).write_text("old\n")
                what, reason = decision(s.pre_edit(rel, tool=tool))
                self.assertEqual(what, "deny")
                self.assertIn("integer cents", reason)

    def test_several_gated_lessons_come_in_one_refusal_and_the_retry_passes(self):
        for i in range(1, 8):
            self.s.add(lesson(rule=f"Billing rule {i}.", scope={"paths": ["src/billing/**"]}), "--distinct")
        for i in range(1, 8):
            self.project.set_mode(f"L-{i:04d}", "block" if i == 4 else "gate")
        _, reason = decision(self.s.pre_edit("src/billing/fees.js"))
        for i in range(1, 8):
            self.assertIn(f"Billing rule {i}.", reason)
        self.assertLess(reason.index("Billing rule 4."), reason.index("Billing rule 1."))  # most enforced first
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")

    def test_a_lesson_already_shown_to_this_agent_is_not_refused_again(self):
        # a Read of the folder put the lesson in front of Claude before the edit
        self.record(BILLING)
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")

    def test_the_refusal_counts_as_shown(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        self.assertEqual(self.s.read("src/billing/fees.js").out, "")

    def test_parallel_edits_refuse_once(self):
        self.record(BILLING)
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda i: self.s.pre_edit(f"src/billing/f{i}.js"), range(6)))
        self.assertEqual([r.code for r in results], [0] * 6)
        self.assertEqual(sum(1 for r in results if decision(r)[0] == "deny"), 1)

    def test_shown_again_after_compaction(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        self.s.compact()
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")

    def test_a_new_session_gates_again(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        s2 = Session(self.project)
        s2.start()
        self.assertEqual(decision(s2.pre_edit("src/billing/fees.js"))[0], "deny")


class Subagents(GateTest):
    def test_the_gate_fires_again_for_a_subagents_first_edit(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js", agent_id="agent-a"))[0], "deny")
        self.assertEqual(self.s.pre_edit("src/billing/fees.js", agent_id="agent-a").out, "")
        # a second subagent has a context of its own
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js", agent_id="agent-b"))[0], "deny")

    def test_a_subagent_going_first_does_not_use_up_the_main_agents_gate(self):
        self.record(BILLING)
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js", agent_id="agent-a"))[0], "deny")
        self.assertEqual(decision(self.s.pre_edit("src/billing/fees.js"))[0], "deny")


class NewFiles(GateTest):
    def test_a_new_file_in_a_scope_with_unshown_reminders_is_refused_once(self):
        self.record(BILLING, mode="remind")
        r = self.s.pre_edit("src/billing/refund.js", tool="Write")
        what, reason = decision(r)
        self.assertEqual(what, "deny")
        self.assertIn("integer cents", reason)
        self.assertRegex(reason, r"(?i)retry.*allowed|allowed.*retry")
        # after that, writes there are allowed
        self.assertEqual(self.s.pre_edit("src/billing/refund.js", tool="Write").out, "")
        self.assertEqual(self.s.pre_edit("src/billing/other.js", tool="Write").out, "")

    def test_an_edit_of_an_existing_file_is_not_gated_by_a_reminder(self):
        self.record(BILLING, mode="remind")
        self.existing("src/billing/fees.js")
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")
        self.assertEqual(self.s.pre_edit("src/billing/fees.js", tool="Write").out, "")  # overwrites: not new

    def test_a_new_file_where_the_reminders_were_already_shown_is_allowed(self):
        self.record(BILLING, mode="remind")
        self.assertTrue(self.s.read("src/billing/fees.js").context())
        self.assertEqual(self.s.pre_edit("src/billing/refund.js", tool="Write").out, "")

    def test_a_new_file_in_a_scope_without_lessons_is_allowed(self):
        self.record(BILLING, mode="remind")
        self.assertEqual(self.s.pre_edit("src/shipping/new.js", tool="Write").out, "")
        self.assertEqual(self.s.pre_edit("README2.md", tool="Write").out, "")

    def test_the_subagent_is_refused_on_its_own_first_new_file(self):
        self.record(BILLING, mode="remind")
        self.assertEqual(decision(self.s.pre_edit("src/billing/a.js", tool="Write"))[0], "deny")
        self.assertEqual(decision(self.s.pre_edit("src/billing/b.js", tool="Write", agent_id="agent-a"))[0], "deny")

    def test_gate_and_reminders_for_a_new_file_come_in_one_refusal(self):
        self.s.add(BILLING)
        self.s.add(lesson(rule="Billing files carry a header.", scope={"paths": ["src/billing/**"]}), "--distinct")
        self.project.set_mode("L-0001", "gate")
        _, reason = decision(self.s.pre_edit("src/billing/refund.js", tool="Write"))
        self.assertIn("integer cents", reason)
        self.assertIn("carry a header", reason)
        self.assertEqual(self.s.pre_edit("src/billing/refund.js", tool="Write").out, "")


class NeverRefused(GateTest):
    def test_edits_outside_any_scope_are_never_refused(self):
        self.record(BILLING)
        for rel, tool in (("src/shipping/rates.js", "Edit"), ("README.md", "Write"), ("src/billing-old/x.js", "Edit"),
                          ("billing/x.js", "MultiEdit"), ("src/new.js", "Write")):
            with self.subTest(rel=rel, tool=tool):
                r = self.s.pre_edit(rel, tool=tool)
                self.assertEqual((r.code, r.out, r.err), (0, "", ""))

    def test_an_edit_outside_the_project_is_never_refused(self):
        self.record(lesson(rule="Any billing folder.", scope={"paths": ["**/billing/**"]}))
        r = self.s.pre_edit("/etc/billing/x.js")
        self.assertEqual((r.code, r.out), (0, ""))

    def test_lessons_that_are_not_active_do_not_gate(self):
        self.record(BILLING)
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace('status: "active"', 'status: "stale"', 1))
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")

    def test_a_reminder_does_not_gate_an_existing_file(self):
        self.record(BILLING, mode="remind")
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")

    def test_task_and_always_on_lessons_never_gate_an_edit(self):
        self.record(lesson(rule="Checkout is server side.", scope={"tasks": ["checkout", "cart"]}),
                    lesson(rule="Always cents.", scope={"always": True}))
        self.assertEqual(self.s.pre_edit("src/billing/fees.js").out, "")

    def test_no_store_means_no_output_and_no_store(self):
        project = type(self.project).make(self)
        r = Session(project).pre_edit("src/billing/fees.js")
        self.assertEqual((r.code, r.out, r.err), (0, "", ""))
        self.assertFalse(project.store.exists())

    def test_odd_payloads_are_ignored(self):
        self.record(BILLING)
        for tool, tool_input in (("Edit", None), ("Edit", "src/billing/x.js"), ("Edit", {}), ("Edit", {"file_path": 7}),
                                 ("Write", {"file_path": ["a"]}), ("NotebookEdit", {"file_path": "src/billing/x"})):
            with self.subTest(tool=tool, tool_input=tool_input):
                payload = {"session_id": self.s.id, "cwd": str(self.project.root), "hook_event_name": "PreToolUse",
                           "tool_name": tool, "tool_input": tool_input}
                r = self.project.hook(payload)
                self.assertEqual((r.code, r.out, r.err), (0, "", ""))

    def test_the_bash_gate_for_nsit_still_works(self):
        r = self.s.pre_bash("nsit list")
        self.assertEqual(decision(r)[0], "allow")


class SecretsAndLimits(GateTest):
    def test_lesson_text_that_looks_like_a_secret_is_never_in_a_refusal(self):
        self.record(BILLING)
        path = self.project.lesson_files()[0]
        key = "sk-ant-" + "A1b2C3d4" * 4
        path.write_text(path.read_text().replace("integer cents", f"integer cents {key}", 1))
        _, reason = decision(self.s.pre_edit("src/billing/fees.js"))
        self.assertNotIn(key, reason or "")

    def test_one_short_line_per_lesson(self):
        self.record(lesson(rule="R" * 400 + ".", scope={"paths": ["src/billing/**"]}))
        _, reason = decision(self.s.pre_edit("src/billing/fees.js"))
        lines = [l for l in reason.splitlines() if l.startswith("- [L-")]
        self.assertEqual(len(lines), 1)
        self.assertLessEqual(len(lines[0]), 160)


class Registered(unittest.TestCase):
    def test_the_hook_is_registered_for_the_editing_tools(self):
        import json
        from harness import PLUGIN
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        matchers = {m for entry in hooks for m in entry["matcher"].split("|")}
        self.assertTrue({"Bash", "Edit", "Write", "MultiEdit", "NotebookEdit"} <= matchers, matchers)


if __name__ == "__main__":
    unittest.main()
