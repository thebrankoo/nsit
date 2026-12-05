# Implement #5: background model check

## Their words

- /mattpocock-skills:implement implement #5 in separate worktree and branch since more work will be done in parallel on this repo

## What I did

- I made a worktree `../nsit-5` on `feature/5-background-model-check`, off `main`.
- I checked, myself, that a detached `claude -p` started from a hook process works (throwaway plugin in a scratch folder: hook returned in 2 ms, the judge outlived the session and wrote its verdict) and noted it on issue #5.
- I wrote the tests first (`tests/test_background_judge.py`, 34 tests, fake judges through `NSIT_JUDGE`), then `solution/lib/nsit/judge.py` and the changes in `hooks.py` and `drafts.py`: UserPromptSubmit starts a detached, redacted judge and returns at once; the verdict is kept in `.state/judge-<prompt_id>.json`; Stop sends back once on LESSON or a high-precision pattern, and without a verdict goes on the high-precision patterns alone; a late LESSON verdict still makes a draft. I wrote the README section on the model call.
- I ran the full suite (325 tests) and `./check`: green.
- I hand-ran the live scenario (`tests/live/judge/run.sh`, real Claude and Haiku) twice and noted the outcome on #5. The first run showed Haiku answering NONE for a remark mixed with a bigger task; I changed the judge prompt and checked it on a small ad-hoc set (8/8 recall, 0/10 false alarms; old prompt 7/8, 0/10).
- I ran the mattpocock code-review skill: two helper agents reviewed the diff, one for standards and one for spec; they told me they ran nothing. I acted on what they found: glossary entries for Judge and Verdict, `--no-session-persistence` on the judge call, no mkdir for a late verdict, a shared `verdict_files` helper, a README note that Stop does not wait for the judge. I did not change: the judge file bypassing `redact.guard` (it holds one fixed word), and the repeated verdict reads.
- I did not merge into `main` or close #5: CLAUDE.md says merge last, and `main` has uncommitted changes and parallel work, so I'm leaving the merge for them.

## Files changed

On `feature/5-background-model-check`: `README.md`, `GLOSSARY.md`, `solution/lib/nsit/judge.py` (new), `solution/lib/nsit/hooks.py`, `solution/lib/nsit/drafts.py`, `tests/harness.py`, `tests/test_background_judge.py` (new), `tests/live/judge/run.sh` and `summarize.py` (new), this entry.

## Where it stands

Done on the branch (two commits plus this entry), `./check` green, reviewed. Waiting for them: merge into `main` with `git merge --no-ff` and close #5. Expect a README conflict with #14 (the README was empty on `main`). Open observation: Claude skipped a plain environment fact after the send-back, because the send-back wording says "decision, correction or temporary rule".
