# Implement #11 in its own worktree

## Their words

> #11 on separate worktree and branch since other parralele work will be done on this repo

(sent with the /mattpocock-skills:implement command)

## What I did

- I fetched issue #11 ("Refuse contradicting and duplicate lessons") and made a worktree `../nsit-11` on branch `feature/11-refuse-contradicting-lessons` off `main`, so the main checkout was not touched.
- I wrote the tests first (`tests/test_conflicts.py`), then built the conflict finder (`conflicts.py`), `--supersedes` / `--update` / `--distinct` in `nsit add`, the archive move, target/polarity checks and the skill text. Other tests that record several lessons in one scope now pass `--distinct`.
- I committed the work and started two helper agents to review it, one for standards and one for the spec. They reported back; I did not check every claim myself. I acted on these findings: same target with the same polarity is now only a "possible duplicate"; `--distinct` can no longer keep a certain contradiction; `--distinct` on an exact duplicate now says it was not applied; the archive step handles a secret refusal; I made `scope.clean` public and trimmed unused code; I added a GLOSSARY entry.
- I ran the live scenario twice with real Claude (`tests/live/conflicts/run.sh`) and posted the outcome as a comment on issue #11 (a request in the issue's acceptance criteria). The offline suite is 226 tests, all passing. `./check` fails only on the empty README.md, which was already empty on `main`.
- I did not merge into `main` or close the issue.

## Files changed

solution/lib/nsit/{cli,conflicts,lesson,render,store,scope}.py, solution/skills/record-lesson/SKILL.md, GLOSSARY.md, tests/{harness,test_conflicts,test_gate,test_hooks,test_scoped_injection}.py, tests/live/conflicts/{run.sh,summarize.py}, this entry.

## Where it stands

Implemented, tested and reviewed on the branch, not merged. Waiting for them to say whether to merge it into `main` and close #11.
