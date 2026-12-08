**Their words:**

yes build it, start with the tracer

**What I did:**

- I ran the existing tracer scenario in `verifier/` once on `main` (1.0.0) as it was. Both sessions did what they should: session 1 recorded L-0001, session 2 had it from the start.
- I wrote a small shared harness (`verifier/nsitv/harness.py`: scratch project, one isolated `claude -p` session, checks, fake-secret maker) and a runner (`verifier/run.py`).
- I ported the tracer to it as `verifier/scenarios/tracer_record_recall.py`, with 19 checks written before the run (lesson kept and quoting the person, right session id, task still done, recalled in session 2, no secret copied, every hook exit 0, cost).
- Run with the plugin: 19/19 passed, $0.087. Control run without the plugin (`NSITV_NO_PLUGIN=1`): 13/19, and the six lesson checks failed as they should, so the checks can fail.
- One weak check: "s2: answer says cents" also passes without the plugin, because the model guesses cents on its own. A rule the model could not guess would make it count.
- The old `scenarios/tracer-record-recall/` shell version is still there, unchanged. I did not commit anything; `verifier/` is untracked.

**Files changed:** new, untracked: `verifier/nsitv/__init__.py`, `verifier/nsitv/harness.py`, `verifier/run.py`, `verifier/scenarios/tracer_record_recall.py`, and run output under `verifier/runs/` (3 new folders). Tracked files: none.

**Where it stands:** tracer done and green. The other flows (failure learned, replace/conflict, ends-when, gate/block, noise, secrets, messy people, simulated-person agent, bug-report writer) are not built yet.
