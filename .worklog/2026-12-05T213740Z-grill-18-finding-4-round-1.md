# Grill #18 finding 4, round 1

## Their words

- `/mattpocock-skills:grill-me explain and grill if needed for bug in issue 19 . the bug is under number 4`

## What I did

- I read issue 19 (closed, has no bug number 4; its item 4 is the conflicts behaviour) and issue 18. I took "number 4" to mean finding 4 of issue 18 and told them so.
- I reproduced finding 4 myself against `solution/lib/nsit/enforce.py`: with scope `^npm test` and `worked` = `npm test -- --run`, the command `npm test -- --run src/a.test.ts` counts as a violation, and with no `worked` every matching command does.
- I asked the first round of questions on what should count as a violation. Nothing is decided yet and I changed no code.

## Files changed

none (this entry only)

## Where it stands

Waiting for them to answer round 1.
