# Model check un-parked, main fast-forwarded and pushed

## Their words

- yes, un-park the model check and fast-forward main

## What I did

- I fast-forwarded `main` from `init` to `setup/starter` (993401c), with a clean `--ff-only` merge.
- I recorded the decision as ADR 0004: a detached Haiku judge started on the user's message, read at Stop, with high-precision patterns as backup and a silent `nsit skip`. It extends ADR 0001's add-on note and cites the prototype branch for the evidence.
- I committed the ADR and the four untracked work-log entries (including this one) on `main`, then pushed `main` to origin. The prototype branch stays local and unpushed.
- I updated my project memory with the decision and the spec details from the prototype findings that aren't in any ADR yet.

## Files changed

- `docs/adr/0004-background-model-check-for-lessons.md` (new)
- `.worklog/` entries committed: 2026-12-04T221939Z, 2026-12-04T222436Z, 2026-12-04T224043Z, and this one.
- Branch `main` fast-forwarded and pushed.

## Where it stands

Done. Next is `/to-spec`, which needs to read `prototypes/hook-probes/FINDINGS.md` from the prototype branch. `./check` still fails, as expected: there's no plugin code yet and the README is empty.
