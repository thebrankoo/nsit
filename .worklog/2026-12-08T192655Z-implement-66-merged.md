**Their words:**

/mattpocock-skills:implement 66

**What I did:**

- I branched `feature/66-remind-on-success` off main and worked test-first through the hook dispatcher, using the payload → `additionalContext` seam from the brief. I started with a red test: a failure lesson scoped to `^node --test test/?` brings nothing up after `node --test test/ 2>&1 | tail -8`. A user-sourced command-only lesson didn't work for that test, because it is always-on.
- I made `PostToolUse` for Bash bring up the lessons covering the command, once per session per agent (`Store.show_once`), under a new "commands" header. A failure still shows them every time. I added tests for: shown once, still shown at a later failure, shown again in a new session, no output for another command, a lesson the command breaks is named only once, and a gate-mode lesson is not repeated after its refusal.
- I committed and ran the code-review skill. Two helper agents reviewed the commit. The standards reviewer said the GLOSSARY "Always-on lesson" entry was now wrong, that ADR 0006 should get an `_Update (#66)_` line instead of an in-place rewrite and ADR 0003 an update line too, and pointed out some duplicated code and unclear names. The spec reviewer found the same glossary gap. It also found that broken lessons took up `INJECT_MAX` places, and that a lesson shown next to a first failure was shown again after a later command that worked.
- I fixed all of that. The failure path now records remind lessons as shown, gate and block are left alone, and a red-then-green test covers it. Broken lessons no longer take places. I split `_violations` from `_violation_note` and renamed `told` to `broken_ids`. I put ADR 0006's paragraph back and added update lines to ADRs 0006 and 0003, and fixed the glossary entry.
- The full suite passed (738 tests) and `./check` had no FAIL; its 2 WARNs are about the work log. Following lesson L-0002, I then merged into main with `--no-ff`, pushed main and closed #66 (done after this entry was written, in the same turn).
- nsit surfaced L-0002 (finish an issue: tests, check, merge, push, close without asking), and I followed it.

**Files changed:** solution/lib/nsit/hooks.py, solution/lib/nsit/render.py, tests/test_failures.py, docs/adr/0006-learn-from-failures-with-evidence.md, docs/adr/0003-just-in-time-injection-with-gate.md, GLOSSARY.md, README.md

**Where it stands:** done: implemented, reviewed, merged, pushed and closed.
