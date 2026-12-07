**Their words:**

Go

**What I did:**

- I created the branch `feature/42-store-symlinks` from `main`.
- I wrote `docs/adr/0011-store-never-follows-symlinks.md` with the decisions from the grilling, and the options we rejected.
- I added a **Store** entry to `GLOSSARY.md`. I first had "ledger" on its avoid list, then took it off, because ADRs 0001, 0002 and 0006 use that word.
- I ran `./check`: no FAIL, 2 WARN, both about earlier work-log entries (some not committed, some with personal paths).
- I posted the agent brief on #42 (comment 7483036005) and moved #42 from `needs-triage` to `ready-for-agent`. It now has `bug`, `ready-for-agent` and `priority: P1`.
- I didn't commit anything: they hadn't asked for a commit.

**Files changed:** docs/adr/0011-store-never-follows-symlinks.md (new), GLOSSARY.md

**Where it stands:** done for triage. #42 is ready for an agent; the ADR and the glossary change are uncommitted on `feature/42-store-symlinks`.
