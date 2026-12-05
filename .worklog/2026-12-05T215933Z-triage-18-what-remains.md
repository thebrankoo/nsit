# Triage #18: what remains

**Their words:**

/mattpocock-skills:triage are there any remaining issues in 18

**What I did:**

- I read #18's body and comments and the issue list. Findings 1, 2, 3, 5, 6 and 7 became #19, #20, #21, #22, #24 and #23, and all of those are closed. Finding 4 is #25, still open, with work in progress on the current branch.
- I checked the three findings that have no issue yet:
  - 8 (commands cut at 2000 characters, no time limit on lesson regexes): still in the code (`scope.py:248`). I reproduced it: `git push --force` placed after 2100 characters does not match, and the same command when short does. The regex part was not tested.
  - 9 (empty README): fixed. README.md has 58 lines and `./check` passes it.
  - 10 (work log): partly open. `./check` warns that 41 of 116 entries are uncommitted and that three entries hold a personal path (the one from the finding plus two from #21).
- I changed nothing on GitHub and posted no comments.

**Files changed:** this entry only.

**Where it stands:** waiting for them to decide on findings 8 and 10 and whether to close #18 once those are settled.
