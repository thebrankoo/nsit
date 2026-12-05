# Grill #18 finding 7, round 1

## Their words

/mattpocock-skills:grill-me explain and grill if needed for bug in issue 19 . the bug is under number 7

## What I did

I read #19 (finding 1, closed and merged) and #18, where finding 7 is "lesson files are re-read and re-parsed several times per hook". I took "number 7" to mean that finding. I read `hooks.py` and `store.py` and counted how often `store.lessons()` runs per hook. I also ran a small benchmark of `store.lessons()` in the scratchpad (outside the repo) and timed the hook's Python import. I explained the finding and asked one question (fix it or drop it). No repo files changed.

## Files changed

none

## Where it stands

Waiting for them: they have not yet said whether finding 7 should be fixed or dropped.
