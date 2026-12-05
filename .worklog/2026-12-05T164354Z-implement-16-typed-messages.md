# Implement #16 (typed messages only): code, tests, docs committed; reviews and live run pending

## Their words

/mattpocock-skills:implement 16

## What I did

- I read issue #16 (revised brief) and the hooks, store and test harness it touches.
- I wrote `tests/test_typed_messages.py` first (26 tests, red), then `solution/lib/nsit/origin.py` (the classifier) and the changes in `hooks.py` and `store.py`. The new tests pass. An earlier full run of the unit suite passed (430 tests); a second full run is still going.
- I updated GLOSSARY.md, ADR 0004, new ADR 0009 and the README, and committed the research note.
- I wrote the live scenario `tests/live/typed-messages/` and started it in the background. It has not finished.
- I committed the work as 4551f1c on `feature/16-typed-messages-only`.
- I started two review agents (standards, spec). The standards agent reported no hard breach; it suggested guarding the two new store writes with `redact.guard` (ADR 0005). I have not applied that yet. The spec agent has not reported.

## Files changed

solution/lib/nsit/origin.py, solution/lib/nsit/hooks.py, solution/lib/nsit/store.py, tests/harness.py, tests/test_typed_messages.py, tests/live/typed-messages/{run.sh,drive.py,summarize.py}, GLOSSARY.md, README.md, docs/adr/0004-background-model-check-for-lessons.md, docs/adr/0009-only-typed-messages-teach.md, docs/research/message-sources.md

## Where it stands

Not finished. Waiting for the live run, the second full-suite run and the spec review. Then: review fixes, `./check`, merge into main and close #16.
