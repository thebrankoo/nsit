# Hook-driven lesson ledger, stored in the project

The plugin keeps one file per lesson under `.claude/nsit/lessons/`, committed with the project, and uses hooks to detect, inject and enforce lessons. Per-session scratch lives in a gitignored `.claude/nsit/.state/`, one folder per session (#40).

## Considered Options

- **Render lessons into `CLAUDE.md` and `.claude/rules/` (Design B)**: rejected because every lesson would exist twice and the copies can drift.
- **Background model curator (Design C)**: rejected as the main mechanism because of extra model calls on the organizers' account, latency, and behaviour that is hard to test and explain. A cheap model check at `Stop` stays possible as an add-on.
- **Store in `${CLAUDE_PLUGIN_DATA}`**: rejected because a grader reading the project, teammates and the code history would not see the lessons.
