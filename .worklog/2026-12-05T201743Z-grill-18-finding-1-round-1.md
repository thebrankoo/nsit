**Their words:**
/mattpocock-skills:grill-me in issue 18 there are 10 bugs. grill me on first one. explaim first what is it so i can get a full picture

**What I did:**
I loaded the grilling skill and read issue #18. Finding 1 says a bare file name in a path scope only matches at the project root.
I read `solution/lib/nsit/scope.py` and the staleness code in `stale.py`. I ran `path_in_scope` myself and confirmed the bug: `web/package.json` does not match `package.json`, but `web/a.sql` does match `*.sql`.
I explained the finding to them, including a knock-on effect: staleness and repair-on-move assume a bare name is a root path.
I asked round 1: which meaning a bare name should have, whether to split this out as its own issue, and whether existing lessons need any migration.

**Files changed:**
- .worklog/2026-12-05T201743Z-grill-18-finding-1-round-1.md

**Where it stands:**
Waiting for them to answer round 1. No code or issue has been changed yet.
