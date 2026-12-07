**Their words:** (no new message; this entry records the background research finishing)

**What I did:** The helper agent finished and told me it wrote `docs/research/race-condition-tests.md`: seven race-condition tests (R1–R7), ranked by likelihood × damage, with code citations and links to the hooks docs, POSIX, Python and flock(2). It said it ran local probes showing five of them (R1–R5) fail today and that it changed no code and made no commit. I spot-checked two of its claims in `solution/lib/nsit/store.py`. Every write uses one shared `<file>.tmp` name (line 523), and `end_lesson` doesn't take the lessons lock itself (lines 364–372). Both are as it described. I didn't re-run its probes.

**Files changed:** `docs/research/race-condition-tests.md` (new, written by the helper agent).

**Where it stands:** done for the research. Waiting for the person to decide whether to open an issue and write the tests (the failing ones as expected failures) and fixes.
