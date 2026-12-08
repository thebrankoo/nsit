# Implement #62: review started

## Their words

- `/mattpocock-skills:implement 62`

## What I did

- I fetched issue #62 ("a checkable leave-alone rule starts in block mode") and branched `feature/62-freeze-rule-starts-block` off `main`. Another session had already merged #63 into `main`.
- I wrote tests first. A "Do not change files in src/legacy/." rule with a path scope should start in block, and its first and second Write should both be refused. A non-freeze path rule should stay in remind, and a freeze rule with no path scope should not start in block.
- I added `_is_checkable_freeze` in `solution/lib/nsit/lesson.py`. `from_input` now uses it together with `states_never` to pick the hardest mode.
- Five existing tests assumed a freeze rule on a path starts in remind. I changed them to hand-set remind, through `set_mode` and a new `add_remind` helper. I also changed `set_mode` in the test harness so it replaces any mode, not only remind.
- I updated the Block entry in `GLOSSARY.md`.
- I ran the full suite (730 tests, all OK) and `./check` (no FAIL, one WARN about personal paths in older worklog entries). I committed the work as 6396cc2.
- I started the code review with two sub-agents, one for standards and one for spec. Both are still running, so I don't know their findings yet.

## Files changed

- `solution/lib/nsit/lesson.py`
- `GLOSSARY.md`
- `tests/harness.py`
- `tests/test_escalate_and_block.py`
- `tests/test_person_lifts_blocks.py`
- `tests/test_sessions_race.py`

## Where it stands

Not finished. The code is committed on `feature/62-freeze-rule-starts-block`, tests and `./check` are green, and the review results are still to come. After that: fix any findings, merge into `main` with `--no-ff` and close #62.
