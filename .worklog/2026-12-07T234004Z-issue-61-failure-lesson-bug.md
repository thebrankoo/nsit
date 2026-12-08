**Their words:**

> record bug 1 only

**What I did:**

- I filed GitHub issue #61, "A failure inside a long compound command can never become a lesson", labelled `bug` and `needs-triage`. It covers:
  - what happened in the real demo session;
  - the cause: `failures.py:132` cuts the whole compound command to 400 characters and drops the `npm test` that failed, then `lesson.py:331` requires `scope.commands` to match that cut-off text;
  - the misleading hint regex;
  - the expected behaviour, a possible fix and a test to add.
- I did not file bug 2 (the legacy rule stored as remind) or bug 3 (the worktree merge not ending the lesson), as they asked.
- After the `gh` call, the plugin's own hook in this session offered the `gh` command as the fix for an earlier failed `python3` one-liner. That was a false match, so I recorded nothing.

**Files changed:** none (the issue is on GitHub).

**Where it stands:** issue #61 is open and not fixed. The demo video is not made yet: I still need to know whether to re-record now or after #61 is fixed.
