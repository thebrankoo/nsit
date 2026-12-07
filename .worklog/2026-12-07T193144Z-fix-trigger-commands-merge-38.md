**Their words:**

yes

**What I did:**

- I wrote `tests/test_trigger_commands.py` first. It failed as expected: an "after merging, push main" lesson scoped to `^git merge --no-ff` counted each merge as a violation and was refusing the merge by the third.
- I fixed it:
  - New `lesson.forbids_command`: a lesson forbids a command if it was learned from a failure, or if its rule or the person's words say "not", "never", "-n't", "avoid", "instead of", "rather than", "stop" or "no longer".
  - `enforce.command_violates` counts a match only when the lesson forbids the command.
  - `lesson.checkable` follows the same rule, so such a lesson moves up at most to gate.
- I amended ADR 0007, the record-lesson skill and the GLOSSARY entry for "Checkable".
- Four existing tests used command lessons with no forbidding wording, such as "Use pnpm to install packages." scoped to `^npm install`. I reworded those lessons as prohibitions ("Use pnpm, not npm, ..."), because under the agreed rule they are no longer broken by the command.
- Full suite: 648 tests OK (2 expected failures belong to other issues). `./check` has no FAIL, 2 WARN.
- I reviewed the diff myself and did not run the code-review sub-agents for this fix.
- I committed the fix on `feature/38-unique-lesson-ids` (9b3d382), merged the branch into `main` with `--no-ff` (52fc518), pushed `main` and closed #38 with a comment.
- I committed the untracked work-log entries and `docs/research/security-tests.md` on `main` and pushed.
- I did not re-record L-0001 yet. The hooks still run from the installed plugin cache (0.1.0), which has the old rule, so a new remind lesson scoped to the merge would move up to block again. Also, `nsit add` keeps only words from the current typed message, and this one was "yes".

**Files changed:**

- solution/lib/nsit/lesson.py, solution/lib/nsit/enforce.py
- solution/skills/record-lesson/SKILL.md, docs/adr/0007-block-only-what-can-be-checked.md, GLOSSARY.md
- tests/test_trigger_commands.py (new), tests/test_escalate_and_block.py, tests/test_edge_cases.py, tests/test_scale.py
- .worklog/ entries and docs/research/security-tests.md (committed)

**Where it stands:**

#38 and the trigger-command fix are done, merged, pushed and closed. Waiting on them to refresh the installed plugin, then to say the push-after-merge rule again so I can record it as a new remind lesson.
