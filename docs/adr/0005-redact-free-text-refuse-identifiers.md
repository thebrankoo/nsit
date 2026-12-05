# Redact free text, refuse identifiers, guard every write

Nothing the plugin keeps may hold a secret (the challenge scores a try 0 for one). One module, `redact.py`, decides what looks like a secret, and every writer in the store goes through it: lessons, `log.jsonl` and `.state/`. The same function is what any text sent to the background model check (ADR 0004) must pass through first.

- **Free text is redacted.** `rule`, `why`, the quoted words, an `until` text and the turn's prompt keep their sentence, with each match replaced by `[REDACTED:<kind>]`. `NAME=value` keeps its name, so a lesson can still say which setting it is about.
- **Identifiers are refused, not redacted.** A glob, command regex, anchor or id with a secret in it would silently stop meaning what it meant (and `[REDACTED:x]` is a character class in a glob). `nsit add` refuses it, naming the field (`scope.paths[1]`) and the kind, never the value.
- **Every write is guarded.** After redaction each field is scanned again, and so is the final text of each file or log line. Anything left refuses the write. Placeholders are masked before scanning, so redacting twice changes nothing.
- **Placeholders must not match the organisers' regexes.** `./check` (and a grader) run them over the files. A credentialed URL is therefore replaced whole, not as `scheme://[REDACTED]@host`.
- **Lessons already on disk** (edited by hand) are scrubbed at session start and logged; one with a secret in an identifier is left out of the digest, with a one-line warning to Claude.
- **Session transcripts are never read.** No code names the hook payload's transcript field.

Detection is by shape, so it errs towards redacting: every upper-case `NAME=value` goes unless the name is a well-known harmless setting (`CI`, `NODE_ENV`, ...) or the value is plain (`true`, `test`, `localhost`); two or more such lines count as a pasted `.env` and every value goes. Long random-looking tokens are caught by mixed case plus digit/letter flipping or very high entropy, which ordinary identifiers, paths, hashes and UUIDs fail.
