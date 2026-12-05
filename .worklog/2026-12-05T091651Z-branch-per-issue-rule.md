# Branch-per-issue rule in CLAUDE.md

## Their words

/mattpocock-skills:writing-for-agents update root claude md so every issue is solved on separate branch, and after done it's merged to main

## What I did

I read the root CLAUDE.md and the existing branches (`feature/<n>-<slug>`, merged with merge commits) and added a short "Issue workflow" section before "Agent skills". It says: one issue per branch off `main`, named `feature/<issue-number>-<few-words>`; when done (`./check` green, reviewed) merge into `main` with `--no-ff` and close the issue. I did not touch the work-log block.

## Files changed

CLAUDE.md

## Where it stands

Done. Not committed.
