**Their words:**
/mattpocock-skills:grill-me go ahead with your recommendation

yes to all

**What I did:**
- I ran the grilling skill on my recommendation for #16 and asked one round of 8 questions, each with my recommended answer. The questions covered: which future `source` values count as not typed; the list of opening texts; keeping the scheduled-task prompts from each Stop as hashes, per session, across compaction; a skip record in `.state/skipped.jsonl`; a new ADR 0009 instead of only a line in ADR 0004; a comment on #16 that revises its tests; a live test in `tests/live/typed-messages/` (a background agent's report and a one-shot `CronCreate`); committing the research note.
- They accepted all 8 recommendations. I checked how `./try-plugin` starts Claude (interactive, so typed messages arrive as `user`; `-p` runs give `sdk`).
- I wrote up the agreed design and asked them to confirm before I start. Two defaults I added without asking are named in the summary: README and `store.py` list `skipped.jsonl`; a Stop without `session_crons` leaves the saved list alone.

**Files changed:** none

**Where it stands:** Waiting for them to confirm the summary. Then I implement #16 on `feature/16-typed-messages-only`.
