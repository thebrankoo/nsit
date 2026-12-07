**Their words:**

implement issue 39

**What I did:**

- Created branch `feature/39-bracketed-folders` off `main`.
- In `_compile` (`solution/lib/nsit/scope.py`), a `[...]` group of two or more characters now matches either as a class or as its own text. One-character groups and negated groups (`[!a]`, `[^a]`) stay a class only.
- Documented the rule in the `scope.py` docstring and in one README paragraph.
- Tests:
  - removed the `expectedFailure` marker from `test_a_folder_named_in_brackets_is_matched_literally`;
  - added tests for a `[...slug]` folder, for `file[0-9].txt` still working as a class, and for `[!a]` not matching its own text;
  - added a staleness test pinning that a lesson scoped to `app/[id]/**` is not stale while the folder exists.
- Ran `./check`: no FAIL, 2 WARN (uncommitted work-log entries, and personal paths in older entries).
- Ran the full suite: 652 tests OK, 1 expected failure (the shared-session finding, not this issue).
- Committed the code, the tests and the three grilling entries for #39 on the branch. I did not commit the other untracked work-log entries, `.claude/nsit/` or `verifier/`.

**Files changed:** `solution/lib/nsit/scope.py`, `README.md`, `tests/test_edge_cases.py`, `tests/test_stale.py`, plus work-log entries.

**Where it stands:** Implemented and committed on the branch. Not merged into `main` and #39 not closed: the workflow asks for a review first.
