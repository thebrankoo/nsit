**Their words:**

what are remaining failing tests

**What I did:**

- I ran the whole suite with `python3 -m unittest discover -s tests`, because pytest isn't installed. 648 tests ran in about 5 minutes and the result was OK. The only failures were 2 expected failures.
- I found the two `@unittest.expectedFailure` tests in `tests/test_edge_cases.py` and matched them to open issues: #40, where two sessions share `.state/turn.json`, and #39, where `[id]` bracket folders are not matched literally.
- I didn't run the live tests in `tests/live`.

**Files changed:** none, apart from this entry.

**Where it stands:** Done, the question is answered. Nothing fails unexpectedly. The two known failures are waiting on #40 (needs-info) and #39 (ready-for-human).
