**Their words:**

yes

**What I did:**

They confirmed the design from the grilling, so I built it.
I committed the two remaining #26 work-log entries on `feature/26-real-project-trials` (a639f84), opened issue #27 and branched `feature/27-returning-remarks` off `main`.
I wrote `solution/lib/nsit/remarks.py` (skipped remarks kept in gitignored `.claude/nsit/remarks.json`, newest 20, one remark per thing said with every turn that said it). I changed the judge to get the remarks numbered and to answer `RETURNING <n>`, the Stop hook to send Claude back once on a returning remark even after a skip, `nsit skip` to keep the words, and `nsit add` to drop the remark that became a lesson. I updated the store's gitignore list, the README's account of what is sent to the model, and the judge's docstring.
I wrote 15 tests in `tests/test_returning_remarks.py`. One existing judge test failed because its fake judge searched the whole prompt, which now also lists skipped remarks; I pointed it at the message section only. I checked that the new tests fail when the remarks aren't sent to the judge (6 failed), then restored the code.
Full suite: 477 tests OK. `./check`: no FAIL, 2 WARN (earlier work-log entries). Committed as 43da56b.
Not done: the `said-twice` live scenario, because the real-project runner is on the unmerged #26 branch and needs three sessions; and no live trial was run (it spends their usage limit).

**Files changed:** solution/lib/nsit/remarks.py (new), solution/lib/nsit/judge.py, solution/lib/nsit/hooks.py, solution/lib/nsit/cli.py, solution/lib/nsit/render.py, solution/lib/nsit/store.py, README.md, GLOSSARY.md, docs/adr/0010-skipped-remarks-come-back-to-the-judge.md, tests/test_returning_remarks.py (new), tests/test_background_judge.py

**Where it stands:** not finished: waiting for them to decide on merging #26 first so the said-twice scenario can be added, and on when to run live trials.
