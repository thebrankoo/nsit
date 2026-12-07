**Their words:**

/implement 34

**What I did:**

- I read issue #34 and created the branch `feature/34-union-merge-log` from `main`.
- In `Store.ensure`, where the store's `.gitignore` is written, I added code that also writes `.claude/nsit/.gitattributes` with `log.jsonl merge=union`. Lines already in the file are kept, and the line is never added twice. Session start calls `ensure`, so a store made before this change gets the file at its next session start.
- I removed the `expectedFailure` marker from `MergedBranches.the_merge_needs_no_hand_resolution`. I added a test that both branches' log lines survive the merge, and a session-start test for an older store that already has a line of its own.
- I added the file to the README table, to the committed-files check in the `Plumbing` tests, to the symlink locations, and to ACCEPTANCE.md (finding 4 and story 59).
- The full suite ran 629 tests, all OK. The 3 expected failures are other issues' findings, including the duplicate lesson ids that #34 leaves out of scope. `./check` showed no FAIL; its 2 WARNs were there before this change. I committed the work as a3a27da on the branch.

**Files changed:**

- solution/lib/nsit/store.py
- README.md
- tests/test_edge_cases.py
- tests/test_hooks.py
- tests/test_store_symlinks.py
- tests/test_acceptance.py
- tests/ACCEPTANCE.md

**Where it stands:**

Waiting for them. The work is done and committed on the branch but not yet reviewed. The workflow needs a review before the `--no-ff` merge into `main` and closing #34.
