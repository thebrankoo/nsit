# Verifier re-run

**Their words:** run tests in verifier again

**What I did:** I ran `./run.py all` in `verifier/`. I only saw the tail of the output. The `hooks_contract` scenario finished with 2 FAILs: a command-scoped remind lesson is not shown after a command that exits 0, and a retraction ("scratch that") is treated as the person saying the rule again. It also had 1 GAP (a `node --test` failure is not offered as a lesson). Then `exploratory_day` crashed with FileNotFoundError, because its run folder `runs/20261208T195749Z-exploratory-day/` did not exist when it wrote `transcript.txt`. I did not see the results of the other scenarios, and I did not investigate the crash. My usage limit ran out.

**Files changed:** none (new `verifier/runs/*` folders from the run).

**Where it stands:** not finished. The crash is not fixed, and the other scenarios' results are unread.
