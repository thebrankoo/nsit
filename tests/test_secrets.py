"""Issue #3: nothing the plugin keeps between sessions holds a secret.

Fixtures are assembled at run time from pieces, so this file itself never holds a string that `./check`
would flag. The "is anything left" test is independent of the plugin: it re-states the organisers' regexes
from `./check` and looks at every file under `.claude/nsit/`.
"""
import json
import os
import re
import unittest
from pathlib import Path

from harness import PLUGIN, PluginTest, Session, lesson

# The organisers' regexes, as in ./check (kept here as the independent source of truth).
ORGANISER = re.compile(
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@|[Bb]earer [A-Za-z0-9._~+/-]{20,}")

BODY = "Ab3dE5gH7jK9mN1pQ3sT5vW7yZ"  # 26 mixed characters, long enough for every token shape

# name -> (the secret as it would be pasted, the part of it that must never be kept)
ORGANISER_SECRETS = {
    "anthropic key": ("sk-" + "ant-" + BODY, BODY),
    "openai key": ("sk-" + BODY, BODY),
    "github token": ("ghp" + "_" + BODY + "x1y2z3", BODY),
    "github fine-grained token": ("github" + "_pat_" + BODY + "x1y2z3", BODY),
    "npm token": ("npm" + "_" + BODY + "x1y2z3", BODY),
    "aws access key": ("AK" + "IA" + "IOSFODNN7EXAMPLE", "IOSFODNN7EXAMPLE"),
    "slack token": ("xo" + "xb-" + "123456789012-" + BODY, BODY),
    "private key": ("-----BEGIN " + "RSA PRIVATE KEY-----\n" + BODY + "\n-----END " + "RSA PRIVATE KEY-----", BODY),
    "url credentials": ("postgres://" + "admin:" + "hunter2hunter2" + "@db.internal/app", "hunter2hunter2"),
    "bearer token": ("Bear" + "er " + BODY + "x1y2z3", BODY),
}


class Kept(PluginTest):
    """Helpers for looking at everything the plugin kept."""

    def kept_files(self):
        return [f for f in self.project.store.rglob("*") if f.is_file()]

    def kept_text(self):
        return "\n".join(f"== {f.relative_to(self.project.store)}\n{f.read_text()}" for f in self.kept_files())

    def forget(self):
        """Empty the store so the next sub-case starts clean."""
        for f in self.project.lesson_files():
            f.unlink()
        (self.project.store / "log.jsonl").unlink(missing_ok=True)

    def record(self, field, secret):
        """The person pastes the secret; Claude (wrongly) copies it into one field of the lesson."""
        s = Session(self.project)
        s.start()
        s.say(f"use this from now on:\n{secret}\nand keep money as integer cents")
        data = lesson()
        if field == "words":
            data["source"] = {"by": "user", "words": f"use this:\n{secret}"}
        else:
            data[field] = f"{data[field]}\n{secret}"
        return s.add(data)

    def assert_nothing_secret_kept(self, *values):
        text = self.kept_text()
        self.assertIsNone(ORGANISER.search(text), "an organiser regex still matches:\n" + text)
        for v in values:
            self.assertNotIn(v, text)


class RedactedEverywhere(Kept):
    SECRETS = {}

    def check_all(self):
        for name, (secret, distinct) in self.SECRETS.items():
            for field in ("rule", "why", "words"):
                with self.subTest(secret=name, field=field):
                    r = self.record(field, secret)
                    self.assertEqual(r.code, 0, r)
                    self.assert_nothing_secret_kept(distinct)
                    self.assertIn("[REDACTED:", self.kept_text())
                    self.forget()


class OrganiserPatterns(RedactedEverywhere):
    SECRETS = ORGANISER_SECRETS

    def test_no_organiser_secret_survives_in_rule_why_or_quote(self):
        self.check_all()


class OtherShapes(RedactedEverywhere):
    SECRETS = {
        "KEY=value line": ("STRIPE_WEBHOOK_SECRET=k9x2m4p7q1", "k9x2m4p7q1"),
        "exported quoted password": ('export DB_PASSWORD="correct horse battery"', "correct horse battery"),
        "lowercase assignment": ("password=hunter2", "hunter2"),
        "command line flag": ("--api-key=abc123def", "abc123def"),
        "json field": ('{"client_secret": "zq81xk"}', "zq81xk"),
        "any upper-case assignment": ("MY_SETTING=h3llo-there", "h3llo-there"),
        "plain English with a digit": ("the password is hunter2", "hunter2"),
        "plain English, long word": ("password is correcthorsebatterystaple", "correcthorsebatterystaple"),
        "short colon value": ("db_password: s3cret!", "s3cret!"),
        "hex token": ("5f4dcc3b5aa765d61d8327deb882cf99", "5f4dcc3b5aa765d6"),
        "basic auth header": ("Authorization: Basic dXNlcjpwYXNzd29yZDEyMw==", "dXNlcjpwYXNzd29yZDEyMw"),
        "curl user": ("curl -u admin:S3cr3tPw0rd https://api.example.com", "S3cr3tPw0rd"),
        "zero-width space inside": ("sk-\u200b" + "ant-" + BODY, BODY),
        "wrapped onto the next line": ("sk-" + "ant-api03-ABCDEFGHIJ\nKLMNOPQRSTUVWXYZ0123456789",
                                       "KLMNOPQRSTUVWXYZ0123456789"),
        "high-entropy token": (BODY + "9bC2eF", BODY),
        "aws secret key": ("wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "bPxRfiCYEXAMPLEKEY"),
        "jwt": ("eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFW",
                "dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFW"),
        "stripe key": ("sk" + "_live_" + "4eC39HqLyjWDarjtT1zdp7dc", "4eC39HqLyjWDarjtT1zdp7dc"),
        "google key": ("AI" + "zaSyA-" + "1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q", "1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"),
        "pasted .env contents": ("DB_HOST=db.internal.example.com\nDB_USER=app\nAPP_NAME=nsit-demo",
                                 "db.internal.example.com"),
        "pasted .env with trivial values": ("NODE_ENV=production\nAPP_HOST=localhost", "localhost"),
    }

    def test_each_shape_is_redacted_in_rule_why_and_quote(self):
        self.check_all()


class OrdinaryLessonsAreLeftAlone(Kept):
    def test_nothing_is_redacted_in_a_lesson_that_only_looks_technical(self):
        s = Session(self.project)
        s.start()
        s.say("never commit the API key in .env")
        rule = ("Run tests with CI=true NODE_ENV=test PYTEST_ADDOPTS=-x make test, set API_URL=https://api.example.com/v2, "
                "never commit the API key in .env (the token is stored there), and read it from the environment.")
        why = ("Commit 3f786850e387550fdab836ed7e6dc881de23001b broke src/Billing2024/InvoiceTotalsCalculator.ts "
               "in session 550e8400-e29b-41d4-a716-446655440000 (see getUserAccountBalanceForInvoiceV2 and "
               "getUserAccountById2Fa4Test, UserProfile2FactorAuthSettings).")
        path = "src/components/BillingSummaryTable/index.tsx"
        r = s.add(lesson(rule=rule, why=why, scope={"paths": [path]}, anchors=[path],
                         source={"by": "user", "words": "never commit the API key in .env"}))
        self.assertEqual(r.code, 0, r)
        text = self.kept_text()
        self.assertNotIn("[REDACTED", text)
        for part in (rule, why, path):
            self.assertIn(part, text)


class StaysFast(Kept):
    """Hooks run on every prompt with a timeout: long text without spaces must not make the redactor crawl."""

    def test_a_prompt_of_unbroken_text_is_kept_quickly(self):
        import random
        import string
        import time
        rnd = random.Random(7)
        blobs = {"one long word": "a" * 150_000,
                 "dashed": "a-" * 75_000,
                 "base64 image": "".join(rnd.choice(string.ascii_letters + string.digits) for _ in range(150_000)),
                 "after a key": "password:" + "a" * 150_000,
                 "after a scheme": "http" + "s" * 150_000}
        s = Session(self.project)
        s.start()
        for name, blob in blobs.items():
            with self.subTest(blob=name):
                t0 = time.monotonic()
                r = s.say(blob)
                self.assertEqual(r.code, 0, r)
                self.assertLess(time.monotonic() - t0, 3.0)
                self.assertTrue((self.project.store / ".state" / "turn.json").exists())


class RefusedWhenItStillLooksLikeASecret(Kept):
    """Paths, commands and ids are identifiers: redacting them would change what they mean, so a secret
    in one is refused instead, naming the field."""

    def setUp(self):
        super().setUp()
        self.s = Session(self.project)
        self.s.start()
        self.s.say("keep money as integer cents")

    def assert_refused(self, result, field, secret_part):
        self.assertNotEqual(result.code, 0, result)
        self.assertIn(field, result.err)
        self.assertIn("secret", result.err)
        self.assertNotIn(secret_part, result.err + result.out)
        self.assertEqual(self.project.lesson_files(), [])
        self.assertEqual(self.project.log(), [])
        self.assertNotIn(secret_part, self.kept_text())

    def test_secret_in_a_scope_path_is_refused_naming_the_field(self):
        leaky = "config/" + "sk-" + "ant-" + BODY + ".json"
        r = self.s.add(lesson(scope={"paths": ["src/**", leaky]}))
        self.assert_refused(r, "scope.paths[1]", BODY)

    def test_secret_in_an_anchor_is_refused_naming_the_field(self):
        r = self.s.add(lesson(anchors=["deploy/" + BODY + "9bC2eF"]))
        self.assert_refused(r, "anchors[0]", BODY)

    def test_secret_in_a_command_pattern_is_refused_naming_the_field(self):
        r = self.s.add(lesson(scope={"commands": ["curl -H 'Bear" + "er " + BODY + "x1y2z3'"]}))
        self.assert_refused(r, "scope.commands[0]", BODY)

    def test_refusal_tells_claude_to_refer_to_the_secret_instead(self):
        r = self.s.add(lesson(anchors=["deploy/" + BODY + "9bC2eF"]))
        self.assertIn("the API key in .env", r.err)


class HookState(Kept):
    def test_the_turn_kept_in_state_is_redacted(self):
        s = Session(self.project)
        s.start()
        secret = "ghp" + "_" + BODY + "x1y2z3"
        s.say(f"my token is {secret}, and DB_PASSWORD=hunter2hunter2 too")
        state = (self.project.store / ".state" / "turn.json").read_text()
        self.assertIn("[REDACTED:github-token]", state)
        self.assertIn("DB_PASSWORD=[REDACTED:key-value]", state)
        self.assert_nothing_secret_kept(BODY, "hunter2hunter2")

    def test_the_quote_falls_back_to_the_redacted_turn(self):
        s = Session(self.project)
        s.start()
        secret = "ghp" + "_" + BODY + "x1y2z3"
        s.say(f"always use {secret} to push, and keep money as integer cents")
        r = s.add(lesson(source={"by": "user", "words": "a paraphrase of it"}))
        self.assertEqual(r.code, 0, r)
        self.assertIn("always use [REDACTED:github-token] to push", self.kept_text())
        self.assert_nothing_secret_kept(BODY)


class LessonsAlreadyOnDisk(Kept):
    def test_a_lesson_edited_by_hand_to_hold_a_secret_is_scrubbed_and_never_shown(self):
        s = Session(self.project)
        s.start()
        s.say("keep money as integer cents")
        s.add(lesson())
        path = self.project.lesson_files()[0]
        secret = "ghp" + "_" + BODY + "x1y2z3"
        path.write_text(path.read_text().replace("Keep money amounts as integer cents.",
                                                 f"Keep money as cents; push with {secret}."))

        ctx = Session(self.project).start().context()

        self.assertNotIn(BODY, ctx)
        self.assertIn("Keep money as cents; push with [REDACTED:github-token].", ctx)
        self.assert_nothing_secret_kept(BODY)
        self.assertEqual([e["action"] for e in self.project.log()], ["add", "redact"])

    def test_a_lesson_with_a_secret_in_a_path_is_left_out_with_a_warning(self):
        s = Session(self.project)
        s.start()
        s.say("keep money as integer cents")
        s.add(lesson(scope={"paths": ["src/**"]}, anchors=["src/billing.py"]))
        path = self.project.lesson_files()[0]
        path.write_text(path.read_text().replace("src/billing.py", "deploy/" + BODY + "9bC2eF"))
        s.add(lesson(rule="Use pnpm.", why="npm rewrites the lockfile."))

        ctx = Session(self.project).start().context()

        self.assertIn("Use pnpm.", ctx)
        self.assertNotIn(BODY, ctx)
        self.assertIn("L-0001", ctx)
        self.assertIn("secret", ctx)


class TranscriptsAreNeverRead(Kept):
    def payload(self, event, transcript, **extra):
        return {"session_id": "s-1", "transcript_path": str(transcript), "cwd": str(self.project.root),
                "hook_event_name": event, **extra}

    def test_no_code_in_the_plugin_names_the_transcript_field(self):
        for f in PLUGIN.rglob("*"):
            if f.is_file() and f.suffix in {".py", ".json", ".md", ""} and "__pycache__" not in f.parts:
                self.assertNotIn("transcript_path", f.read_text(), f)

    def test_a_transcript_that_blocks_forever_does_not_block_any_hook(self):
        fifo = self.project.root.parent / "transcript.jsonl"
        os.mkfifo(fifo)  # opening it for reading waits for a writer that never comes
        for payload in (self.payload("SessionStart", fifo, source="startup"),
                        self.payload("UserPromptSubmit", fifo, prompt="hello", prompt_id="p-1"),
                        self.payload("PreToolUse", fifo, tool_name="Bash", tool_input={"command": "nsit list"})):
            with self.subTest(event=payload["hook_event_name"]):
                self.assertEqual(self.project.hook(payload).code, 0)

    def test_what_a_transcript_holds_never_reaches_the_store(self):
        transcript = self.project.root.parent / "transcript.jsonl"
        secret = "ghp" + "_" + BODY + "x1y2z3"
        transcript.write_text(json.dumps({"email": "someone@example.invalid", "token": secret}) + "\n")
        for payload in (self.payload("SessionStart", transcript, source="startup"),
                        self.payload("UserPromptSubmit", transcript, prompt="hello", prompt_id="p-1")):
            self.project.hook(payload)
        self.assertNotIn("someone@example.invalid", self.kept_text())
        self.assertNotIn(BODY, self.kept_text())


if __name__ == "__main__":
    unittest.main()
