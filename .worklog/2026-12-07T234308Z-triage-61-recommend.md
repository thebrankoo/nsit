**Their words:**

/mattpocock-skills:triage bug 61

**What I did:**

- I read issue #61 ("A failure inside a long compound command can never become a lesson"), the tracker and label docs, ADR 0006/0007, the glossary, and the code it cites: `failures.py` (`record`, `fixed_by`, `similar`), `scope.py` (`command_parts`, `main_part`, `command_hint`, `command_matches`), `lesson.py` `_evidence`, `render.py` hints, `enforce.py` `command_violates`.
- Redundancy check: nothing in the code keeps the failing part of a compound command; `main_part` is only applied later, to the already-flattened stored command. No `.out-of-scope/` folder exists, so no prior rejection.
- I reproduced it with a throwaway test in my scratchpad (not in the repo), through the real hook and CLI. Confirmed, and the cause is wider than the issue says: `failures.record` flattens newlines (`_squash`) before keeping the command, so even a short heredoc + `npm test` is kept as one part ending in `EOF npm test`. `nsit add` with `^npm test` is refused and the hint is `^EOF npm( |$)`. In the long case the 400-character cut also hides `npm test`, the hint comes from the JS, and the "it worked" proposal after `npm run test:unit` never shows at all.
- I recommended `bug` + `ready-for-agent` and asked the person how to go on. I have not changed labels or posted anything on the issue yet.

**Files changed:** none (this log entry only).

**Where it stands:** waiting for them: they need to approve the recommendation before I post the agent brief and change the label.
