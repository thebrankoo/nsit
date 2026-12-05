**Their words:**

/mattpocock-skills:implement 19

**What I did:**

- I read issue #19 ("A bare file or folder name in a path scope only matches at the project root") and branched `feature/19-bare-name-any-folder` off `main`.
- Test first: I added the 11 glob-shape cases, plus a block test, two stale/repair tests and a conflicts test. I saw 7 of them fail.
- I fixed `scope.py`. A name with no slash now matches in any folder, and a leading `/` or `./` ties a pattern to the root. I added `is_rooted`, `any_folder` and `scope_key`. `same_scope` now tells `/package.json` from `package.json`. Staleness and repair skip any-folder globs, and a repair keeps the `/`. I updated the docstring and the `SKILL.md` "paths" bullet.
- While the full suite was running, another session working on #20 switched the main checkout to `feature/20-padded-until-date`. It stashed my uncommitted #19 changes as "wip #19 bare-name-any-folder". I left that tree alone. I made a separate worktree `../nsit-19` for the #19 branch and applied the stash there. The stash is still in the stash list, untouched.
- In the worktree the full suite passed (435 tests) and `./check` was green. I committed.
- I ran the code-review skill. A Standards helper agent reported no hard violations. It pointed out that ADR 0008 wasn't updated, and that the `_area` docstring and duplicated rule were now out of date. A Spec helper agent reported nothing missing. It said repair rewrote globs that had not moved (`./x` → `/x`).
- From those reviews I added an `_Update (#19)` line to ADR 0008, fixed the `_area` docstring (its behaviour stays the same, as the spec asks), and made repair keep globs that didn't move as written. I added a test for that. The full suite and the stale tests pass, and I committed.

**Files changed:**

- solution/lib/nsit/scope.py
- solution/lib/nsit/conflicts.py
- solution/lib/nsit/stale.py
- solution/skills/record-lesson/SKILL.md
- docs/adr/0008-stale-follows-git.md
- tests/test_scoped_injection.py
- tests/test_escalate_and_block.py
- tests/test_stale.py
- tests/test_conflicts.py

**Where it stands:**

Implemented, reviewed and committed on `feature/19-bare-name-any-folder` (in the worktree `../nsit-19`). Not merged into `main` and the issue isn't closed: waiting for them. The main checkout is on #20's branch in another session. The leftover stash `wip #19 bare-name-any-folder` can be dropped, since its contents are committed.
