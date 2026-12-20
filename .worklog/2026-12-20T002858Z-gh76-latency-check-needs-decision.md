## Their words

(no new messages since the last entry)

## What I did

- Bees filled the three cells of the plan for #76 in a swarm, and I capped them on `hive/GH-76`. C1 (worker, guard, inspector) added `stale.moved_scripts`. C3 (worker, guard, inspector) updated the README, ADR 0008 and GLOSSARY. C2 (worker, guard, inspector) made `PreToolUse` refuse a Bash command whose script git shows moved, naming the new path. Each passed on its first attempt.
- The harvest guard bee reported `./check` exit 0 (2 warnings) and 789 unit tests passing.
- The harvest inspector bee stung on one point: nobody had run `./verifier/run.py hooks_contract` (acceptance criterion 3). I wrote an extra cell C4 for it, which asks for that run to exit 0.
- The C4 worker bee ran it and reported BLOCKED. Latency passes: every hook is under 2 s at 72 lessons, max 0.85 s at SessionStart. But the run exits 1 on two FAILs, which the worker says also occur on `main`: a command-scoped reminder shown on success, and retraction handling. I did not rerun this myself.
- I asked the person how to treat criterion 3.

## Files changed

- `solution/lib/nsit/stale.py`, `solution/lib/nsit/hooks.py`, `solution/lib/nsit/render.py`, `tests/test_moved_scripts.py`, `tests/test_stale.py`, `tests/ACCEPTANCE.md`, `README.md`, `docs/adr/0008-stale-follows-git.md`, `GLOSSARY.md` (committed on `hive/GH-76`), `.worklog/` (entries)

## Where it stands

Waiting for them: C4 is open until they decide whether criterion 3 means "latency within the contract" (met) or "the whole contract exits 0" (blocked by FAILs that also occur on main).
