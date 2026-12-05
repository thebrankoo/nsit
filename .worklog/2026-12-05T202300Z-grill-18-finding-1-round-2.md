**Their words:**
yes to all

**What I did:**
I recorded their round 1 decisions for finding 1 of #18:
- a bare name matches in any folder, and `/name` or `./name` means the root file only;
- the finding becomes its own `ready-for-agent` issue;
- no migration of existing lessons.

I read how path scopes are used in `stale.py`, `conflicts.py`, `lesson.py` (`_scope`) and `skills/record-lesson/SKILL.md`.
`conflicts.py` already treats a slash-less pattern as "any folder". `clean()` strips the leading `/`, which the new root anchor needs.
I asked round 2: whether bare folder names also match in any folder, whether staleness and repair skip bare names, whether `same_scope` tells anchored names apart, and whether the skill and docstring get a line about this.

**Files changed:**
- .worklog/2026-12-05T202300Z-grill-18-finding-1-round-2.md

**Where it stands:**
Waiting for them to answer round 2. No code or issue has been changed yet.
