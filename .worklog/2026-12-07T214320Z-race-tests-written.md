**Their words:** first write tests in  tests/test_sessions_race.py

**What I did:** I read the lesson store, drafts, session-start and ending code and the existing test patterns. I tried to open a GitHub issue for this work, as the repo workflow asks, but the permission check blocked the `gh issue create` call, so there is no issue yet. I made a local branch, `feature/sessions-race-tests`, without an issue number.

I wrote `tests/test_sessions_race.py` with 9 tests:
- 7 marked `expectedFailure` (R1 to R6 from the research).
- 2 guards that pass.

Each race is forced deterministically. The run under test goes in a subprocess with one plugin function wrapped, and that wrapper starts the competing run at the right moment. The wrapper waits up to 3 s and then lets its own write go, so the tests also won't hang once the writes are locked.

I turned off the expected-failure markers and ran the tests. Each of the 7 failed on the race itself, not on setup. For R4 I also checked that a fresh session does see the updated text. The full suite passed: 671 tests, 7 expected failures. `./check` had no FAIL, and its 2 WARNs are about older work-log entries. I added a section on these gaps to `tests/ACCEPTANCE.md`.

Nothing is committed.

**Files changed:** `tests/test_sessions_race.py` (new), `tests/ACCEPTANCE.md`.

**Where it stands:** the tests are done. Waiting on the person to open the issue (blocked for me) or let me open it, and to say whether to commit and then start the fixes.
