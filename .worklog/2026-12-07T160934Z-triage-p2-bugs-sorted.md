**Their words:**

/mattpocock-skills:triage all p2 bugs and sort them by low hanging fruits

**What I did:**

I listed the open issues labelled `bug` and `priority: P2` with `gh` (seven: #31, #32, #34, #39, #45, #46, #48) and read their bodies and triage comments.
I looked at the code behind the smaller ones (`Store.ensure` in `solution/lib/nsit/store.py`, the session-start loop in `solution/lib/nsit/hooks.py`, `nsit list` in `cli.py`) to judge their size.
I sorted them from least to most effort and sent the list to the person. I changed no labels and posted no comments.

**Files changed:** none (only this entry).

**Where it stands:** done. Waiting for them to pick an issue to start on or triage further.
