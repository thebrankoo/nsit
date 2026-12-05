**Their words:**

/mattpocock-skills:implement #22

**What I did:**

- I read issue #22 ("Checking whether a command fixed a failure writes failures.json on every successful Bash command") and branched `feature/22-fixed-by-no-write` off `main`.
- Test first: I added two tests to `tests/test_failures.py` (class `ASuccessOnlyLooks`), run through the real hooks: a successful command in a new project makes neither `failures.json` nor `failures.lock`, and an unrelated success after a failure leaves `failures.json` unchanged in content and modification time. Both failed before the fix.
- In `solution/lib/nsit/failures.py`, `fixed_by` now reads `failures.json` without the lock and returns None when nothing matches, and only takes the lock (reading and checking again) on a match. `_mutate` compares the entries before and after as JSON and skips the save when nothing changed.
- `tests/test_failures.py`: 42 OK. Full suite: 442 OK. `./check`: no FAIL, two WARNs, both about earlier work-log entries (not committed; personal paths in three older entries), which I must not edit.
- I ran the code-review skill. Two helper agents reviewed in parallel. The standards reviewer told me it found no hard violations and suggested renaming the inner helper `fixed` and naming the repeated test timestamp; I made both changes and re-ran the file (42 OK). The spec reviewer told me every decided behaviour is implemented and nothing looks wrong. It noted that the uncommitted `CLAUDE.md` change on this branch is unrelated to #22, that a corrupt `failures.json` is no longer rewritten clean when nothing changed (follows the spec), and that a row without a `command` key would raise in `fixed_by` (it already did before this change).
- I committed the fix as d80ab77, leaving `CLAUDE.md` out. I did not merge or close the issue.

**Files changed:**

- `solution/lib/nsit/failures.py`
- `tests/test_failures.py`

**Where it stands:** Implemented, reviewed and committed on `feature/22-fixed-by-no-write`. Waiting for them: the merge into `main` (`--no-ff`) and closing #22, and a decision on where the unrelated `CLAUDE.md` edit belongs.
