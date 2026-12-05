"""Issue #2: a lesson recorded in one session is in front of Claude from the start of the next."""
import json
import unittest

from harness import PluginTest, Session, lesson


class RecordAndRecall(PluginTest):
    def test_lesson_recorded_in_session_1_is_shown_at_start_of_session_2(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("btw keep money as integer cents, floats bit us in invoices. anyway, add a total() helper")
        r = s1.add(lesson())
        self.assertEqual(r.code, 0, r)

        files = self.project.lesson_files()
        self.assertEqual(len(files), 1)
        self.assertIn("Keep money amounts as integer cents.", files[0].read_text())
        log = self.project.log()
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["action"], "add")

        ctx = Session(self.project).start().context()
        lines = [l for l in ctx.splitlines() if "Keep money amounts as integer cents." in l]
        self.assertEqual(len(lines), 1, ctx)

    def test_source_comes_from_the_current_turn(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("btw keep money as integer cents, floats bit us in invoices. anyway, add a total() helper")
        s1.add(lesson())

        text = self.project.lesson_files()[0].read_text()
        self.assertIn(f'"session": "{s1.id}"', text)
        self.assertIn('"time": "2026-12-05T10:00:00Z"', text)
        self.assertIn('"words": "keep money as integer cents"', text)

    def test_words_not_in_the_message_are_replaced_by_the_message(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("Prices are integer cents here.")
        s1.add(lesson(source={"by": "user", "words": "a paraphrase Claude made up"}))

        text = self.project.lesson_files()[0].read_text()
        self.assertIn('"words": "Prices are integer cents here."', text)
        self.assertNotIn("paraphrase", text)

    def test_scoped_lessons_are_not_shown_at_session_start(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("billing files use integer cents")
        r = s1.add(lesson(rule="Billing code uses integer cents.", scope={"paths": ["src/billing/**"]}))
        self.assertEqual(r.code, 0, r)

        ctx = Session(self.project).start().context()
        self.assertNotIn("Billing code uses integer cents.", ctx)

    def test_session_start_always_gives_the_standing_instruction(self):
        ctx = Session(self.project).start().context()
        self.assertIn("nsit add", ctx)

    def test_lessons_come_back_after_compaction(self):
        s1 = Session(self.project)
        s1.start()
        s1.say("keep money as integer cents")
        s1.add(lesson())
        ctx = s1.start(source="compact").context()
        self.assertIn("Keep money amounts as integer cents.", ctx)


class LessonFile(PluginTest):
    HEADINGS = ["## Rule", "## Why", "## Where it came from", "## Where it applies", "## Ends when"]

    def add_one(self, **over):
        s = Session(self.project)
        s.start()
        s.say("keep money as integer cents, floats bit us")
        r = s.add(lesson(**over))
        self.assertEqual(r.code, 0, r)
        return self.project.lesson_files()[0]

    def test_body_has_the_five_headings_in_order(self):
        text = self.add_one(until="the invoice rewrite is merged").read_text()
        positions = [text.index(h) for h in self.HEADINGS]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("the invoice rewrite is merged", text.split("## Ends when")[1])

    def test_frontmatter_is_one_json_value_per_line(self):
        text = self.add_one().read_text()
        front = text.split("---\n")[1]
        keys = [line.split(":", 1)[0] for line in front.splitlines()]
        self.assertEqual(keys, ["id", "status", "mode", "rule", "why", "source", "scope", "until",
                                "anchors", "violations", "supersedes"])
        for line in front.splitlines():
            json.loads(line.split(":", 1)[1])

    def test_body_is_regenerated_from_frontmatter(self):
        f = self.add_one()
        text = f.read_text()
        edited = text.replace('rule: "Keep money amounts as integer cents."',
                              'rule: "Keep money amounts as integer cents, never floats."', 1)
        self.assertNotEqual(edited, text)
        edited = edited.split("\n---\n")[0] + "\n---\n\nsomeone wrote this body by hand\n"
        f.write_text(edited)

        Session(self.project).start()

        text = f.read_text()
        self.assertNotIn("by hand", text)
        self.assertIn("## Rule\n\nKeep money amounts as integer cents, never floats.", text)
        for h in self.HEADINGS:
            self.assertIn(h, text)
        self.assertEqual([e["action"] for e in self.project.log()], ["add", "render"])

    def test_regenerating_keeps_frontmatter_keys_it_does_not_know(self):
        f = self.add_one()
        f.write_text(f.read_text().replace("---\n\n#", 'reviewed_by: "a teammate"\n---\n\nstale body #', 1))

        Session(self.project).start()

        text = f.read_text()
        self.assertIn('reviewed_by: "a teammate"', text)
        self.assertNotIn("stale body", text)


class LineSeparators(PluginTest):
    """Issue #21: U+2028, U+2029 and U+0085 inside a field must not cut its frontmatter line in two."""
    SEPARATORS = ["\u2028", "\u2029", "\u0085"]
    WORDS = "keep money\u2028as integer cents,\u2029floats\u0085bit us"
    RULE = "Keep money\u2028amounts\u2029as\u0085integer cents."

    def frontmatter(self, f):
        return f.read_text(encoding="utf-8").split("\n---\n")[0]

    def test_separators_in_the_persons_words_are_saved_escaped_on_one_line(self):
        s = Session(self.project)
        s.start()
        s.say(self.WORDS)
        r = s.add(lesson(source={"by": "user", "words": self.WORDS}))
        self.assertEqual(r.code, 0, r)

        front = self.frontmatter(self.project.lesson_files()[0])
        for sep in self.SEPARATORS:
            self.assertNotIn(sep, front)
        source = [l for l in front.split("\n") if l.startswith("source:")]
        self.assertEqual(len(source), 1, front)
        self.assertEqual(json.loads(source[0].split(":", 1)[1])["words"], self.WORDS)

        ctx = Session(self.project).start().context()
        self.assertIn("Keep money amounts as integer cents.", ctx)
        self.assertIn("Keep money amounts as integer cents.", self.project.nsit("list").out)

    def old_file(self):
        """A lesson file as the plugin used to write it: the separators raw inside the rule, the person's words
        and a key someone added by hand. The body is stale, so the next session start rewrites the file."""
        s = Session(self.project)
        s.start()
        s.say(self.WORDS)
        s.add(lesson(source={"by": "user", "words": self.WORDS}))
        f = self.project.lesson_files()[0]
        front = self.frontmatter(f)
        for sep in self.SEPARATORS:
            front = front.replace(json.dumps(sep)[1:-1], sep)  # the escape ("\\u2028") back to the raw character
        front = front.replace('rule: "Keep money amounts as integer cents."',
                              "rule: " + json.dumps(self.RULE, ensure_ascii=False))
        front += "\nreviewed_by: " + json.dumps("a\u2028teammate", ensure_ascii=False)
        f.write_text(front + "\n---\n\nstale body\n", encoding="utf-8")
        return f

    def test_a_file_saved_with_raw_separators_loads_whole(self):
        f = self.old_file()
        for sep in self.SEPARATORS:
            self.assertIn(sep, f.read_text(encoding="utf-8"))

        ctx = Session(self.project).start().context()

        self.assertIn(self.RULE, ctx)
        self.assertIn(self.RULE, self.project.nsit("list").out)
        text = f.read_text(encoding="utf-8")
        self.assertIn("## Rule\n\n" + self.RULE, text)
        front = self.frontmatter(f)
        for sep in self.SEPARATORS:
            self.assertNotIn(sep, front)
        fields = dict(l.split(":", 1) for l in front.split("\n")[1:])
        self.assertEqual(json.loads(fields["rule"]), self.RULE)
        self.assertEqual(json.loads(fields["source"])["words"], self.WORDS)
        self.assertEqual(json.loads(fields["reviewed_by"]), "a\u2028teammate")

    def test_a_file_with_windows_line_endings_still_loads(self):
        s = Session(self.project)
        s.start()
        s.say("keep money as integer cents")
        s.add(lesson())
        f = self.project.lesson_files()[0]
        f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))

        ctx = Session(self.project).start().context()

        self.assertIn("Keep money amounts as integer cents.", ctx)


if __name__ == "__main__":
    unittest.main()
