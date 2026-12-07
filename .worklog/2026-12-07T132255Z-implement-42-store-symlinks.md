**Their words:**

/mattpocock-skills:implement 42

**What I did:**

- I worked test-first on `feature/42-store-symlinks`, at the seams agreed in the grilling: hook stdin, the `nsit` CLI, and the background judge, all through `tests/harness.py`.
- Red, then green, in three slices: session start with a linked `.state`; every `nsit` command; and a judge whose `.state` is swapped for a link while it runs. Each new test failed first: the victim folder was emptied or written to, or the commands wrote and exited 0.
- The fix:
  - `Store.symlinks()` checks `.claude` and `.claude/nsit`, then walks the store without following links.
  - The hook dispatcher stops when the store holds a link; only session start speaks, with the "nsit is off" message.
  - The CLI prints that message and exits 1.
  - The judge checks again just before it writes its verdict, and writes nothing if it finds a link.
  - The message itself is `render.store_off`.
- I wrote the full sweep from the brief: 12 link locations × outside, inside and dangling targets × every hook and command, checking that a folder next to the project, a temp HOME and an `inside/` folder stay byte-for-byte unchanged. With the fix stashed, all 36 cases failed; with it back, they pass.
- I added a README paragraph that names the test backing "Nothing is written to your home folder".
- Two helper agents reviewed the change. Per their reports:
  - The standards reviewer found no hard breaches, and flagged the "session" vs "run" wording, the rule sentence in the glossary, a borrowed `REPORT_MAX`, an unused `found = []`, and a judge test with no control run.
  - The spec reviewer flagged: the list cut at 5 links though the brief says "every symlink"; the judge checking before it writes, not at its start; the judge not being run in each sweep case.
- What I changed after the reviews:
  - The message now names up to 20 links (its own `LINKS_MAX`), then "and N more under `.claude/nsit/`". The cap is there because a hostile repo could commit thousands.
  - The message wording is now "nsit is off: …", plus "start a new session so the lessons are shown again".
  - I reworded ADR 0011 to say the judge checks just before it writes, and that the message names up to 20 links.
  - I cut the rule sentence from the glossary entry.
  - I added a control test that shows the slow judge does write when there is no link, and a test with 25 links.
- I left the judge out of the sweep cases: once the store is off, the judge is never started, so there is nothing to observe there.
- The full suite passed: 588 tests, OK, with 7 expected failures that were already marked. `./check`: no FAIL, 2 WARN, both about earlier work-log entries.
- I committed this issue's work and its work-log entries to `feature/42-store-symlinks`. I didn't merge or push.

**Files changed:** solution/lib/nsit/store.py, solution/lib/nsit/hooks.py, solution/lib/nsit/cli.py, solution/lib/nsit/judge.py, solution/lib/nsit/render.py, tests/test_store_symlinks.py (new), README.md, GLOSSARY.md, docs/adr/0011-store-never-follows-symlinks.md (new)

**Where it stands:** implemented and committed on the branch, not merged. Merging into `main` and closing #42 is waiting for them. The 20-link cap goes against the brief's "lists every symlink", and they should OK it.
