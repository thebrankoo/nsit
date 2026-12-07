# The store never follows a symlink: any symlink turns nsit off for the run

A repository can commit a symlink inside `.claude/nsit/`, and git checks it out as a symlink. Every file operation in the store followed links. In a probe, `.claude/nsit/.state -> ../../..` made session start delete the clone and every folder next to it. A `log.jsonl` link appended lesson text to a shell startup file, and that text ran when the file was sourced. One committed file is enough: no code, nothing to approve, and it fires at every session start. Evidence: `docs/research/security-tests.md` (S1) and issue #42.

The decision:

- **Any symlink is refused, wherever it points.** If `.claude`, `.claude/nsit` or anything inside the **store** is a symlink, nsit is off for that run. A link that points inside the project, or nowhere, counts the same. Only the parts below the project root are checked: the project folder, or a folder above it, may be reached through a link (macOS temp folders live behind `/var -> /private/var`).
- **One check, at the start.** Every hook run and every `nsit` command walk the store once, without following links, before anything else. Reads are covered too. A link made during a session is caught at the next run. The background judge (ADR 0004) only starts from a hook that passed the check, and it reads nothing from the store; it walks the store again just before it writes its verdict, and writes nothing if it finds a link.
- **Off means off.** Nothing in the store is read, written or deleted, for as long as the link is there. Session start (startup, resume, clear, compact) tells Claude that nsit is off and which links it found (up to 20), asks it to tell the person and not to remove the links itself, and says how to fix it: remove the link, then start a new session so the lessons are shown again. Every other hook stays silent. An `nsit` command prints the same message and exits with an error, so Claude never thinks a lesson was saved.
- **Tested.** For each place a link can sit, and for links that point outside, inside and nowhere, every hook and command leaves the home folder and a folder next to the project byte-for-byte unchanged. That turns the README's "Nothing is written to your home folder" into a tested claim.

## Considered Options

- **Replacing the link with a real file or folder**: rejected. The plugin would quietly change a file someone committed.
- **Skipping only what goes through the link**: rejected. It leaves a half-working store that is hard to reason about and to test.
- **Allowing links that resolve inside the project** (a monorepo sharing one store): rejected. Nobody asked for it, and "where does this point" is exactly where the bugs hide.
- **Checking each path just before use**: rejected. Every file operation would need it, and one missed spot brings the bug back.
- **`O_NOFOLLOW` and unique temp names as a second layer**: rejected. They only help against a link swapped in between the check and the write, which needs code already running on the machine, outside the trust boundary.

## Consequences

A project whose whole `.claude/` folder is a symlink (shared settings) has nsit off for good, and every session start says why. The `.claude/rules/` scan is outside the store and is S8 (#49), which can reuse the same check.
