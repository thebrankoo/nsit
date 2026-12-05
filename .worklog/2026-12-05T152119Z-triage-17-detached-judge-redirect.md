**Their words:**

/mattpocock-skills:triage 17

**What I did:**

- I read issue #17 (the detached judge must redirect its output, or each message waits up to 10 s) and the repo's label mapping. There is no `.out-of-scope/` folder.
- I found it already implemented: `solution/lib/nsit/judge.py` `start()` launches the judge with stdout/stderr to DEVNULL, `close_fds=True` and `start_new_session=True`, and writes then closes stdin right away. This came in with commit dbde543 (#5).
- I found the test the issue asks for, `NeverWaits` in `tests/test_background_judge.py` (it names #17): a judge stub that sleeps 30 s, and the hook must return in under 1 s. I ran it and both tests passed in 0.43 s.
- I recommended closing #17 as wontfix (already implemented), category bug, and asked before changing anything on GitHub.

**Files changed:** none (only this log entry)

**Where it stands:** Waiting for them: I'll comment, relabel and close #17 once they agree.
