**Their words:**

> What are 7 expected failures in testing

**What I did:**

- I searched the tests for `@unittest.expectedFailure`. There are 7: one in `tests/test_acceptance.py` and six in `tests/test_edge_cases.py`. All of them are findings of #28 that are known and not fixed yet.
- I matched each one to its open GitHub issue: #33, #31, #34, #38, #40, #39 and #32. Each issue is open.
- I explained them to the person and changed nothing.

**Files changed:** none (only this log entry)

**Where it stands:** Done, the question is answered.
