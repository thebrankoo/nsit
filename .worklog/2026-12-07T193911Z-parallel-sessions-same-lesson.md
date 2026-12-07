**Their words:**
investigate what happens in this flow. user runs 3 sessions in parallel, each session updates the same lession, how would it be resolved?

**What I did:**
I read how the store writes lessons (store.py, cli.py add/end, hooks.py session_start/stop, ids.py renumber, lesson.py source filling) and looked at which writes take the lessons lock.
In a throwaway project in the scratchpad I ran three `nsit add --update L-0001` at once, three `nsit add --supersedes L-0001` at once, and `nsit end` racing `nsit add --update` 15 times.
Findings: three updates all report "Updated", the last writer wins and the other two survive only in log.jsonl. Three supersedes made two new active lessons (L-0002, L-0003) that both replace L-0001, and the third was refused. Because `nsit end` takes no lock, end racing update left the lesson both archived (ended) and active (updated) in 15 of 15 runs. On top of that, `.state/turn.json` is shared by every session in the project, so a lesson can take its source words from another session's message, and a session start clears the other sessions' state.
I changed no code and filed no issue.

**Files changed:**
.worklog/2026-12-07T193911Z-parallel-sessions-same-lesson.md (scratch files only in the session scratchpad)

**Where it stands:**
Done as an investigation. Waiting for them to say whether to file issues and fix the races.
