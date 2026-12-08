# Check warnings: committed worklog, left old entries alone

## Their words

check script has 2 warnings, 1 is something stale. can you fix it

## What I did

- I ran `./check`. It gave two WARNs: 16 `.worklog/` entries not committed, and six old entries containing a personal path (`/Users/branko/...`).
- I committed the 16 untracked entries on `feature/62-freeze-rule-starts-block` (only `.worklog/`, nothing else). That WARN is gone.
- I did not touch the six old entries with personal paths: the work-log rules say never to change an earlier entry. I told the person and left the choice to them.
- This new entry is itself uncommitted, so `./check` will warn about that one entry again until it is committed.

## Files changed

- Committed (already existing): 16 files in `.worklog/` dated 2026-12-07 and 2026-12-08
- Added: `.worklog/2026-12-08T080259Z-check-warnings-worklog-commit.md`

## Where it stands

One WARN fixed. The other (personal paths in six old entries) is waiting for the person to decide whether to override the "never edit earlier entries" rule.
