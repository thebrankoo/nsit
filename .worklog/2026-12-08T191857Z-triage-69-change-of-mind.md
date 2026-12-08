# Triage #69: change of mind cannot replace a block, short-reply person not told

## Their words

- /mattpocock-skills:triage 69

## What I did

- I read issue #69, `docs/agents/*`, `GLOSSARY.md`, ADRs 0007 and 0012, `verifier/FINDINGS.md` (finding 4), and the code in `solution/lib/nsit/cli.py` and `lesson.py`.
- I reproduced it myself in a scratch project outside the repo (the scratchpad folder): `nsit add` with the pnpm lesson (rule says "never npm", the person's words do not) was recorded in **block**; then `CLAUDECODE=1 nsit add --supersedes L-0001` was refused with a message that says "Tell them what should change and why", with nothing about putting it in the reply when a short one was asked for, and nothing about `nsit skip`.
- I gave the person my recommendation (bug, two small changes) and asked one question about changing ADR 0007. I did not apply labels, comment on the issue or write a brief yet: waiting for their answer.

## Files changed

none (only this entry)

## Where it stands

Waiting for them. Issue #69 is still `bug`, `needs-triage`, `priority: P2`.
