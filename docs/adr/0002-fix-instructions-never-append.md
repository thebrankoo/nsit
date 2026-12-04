# Fix existing instructions in place, never append lessons to CLAUDE.md

Lessons live only in the ledger. The plugin edits `CLAUDE.md` and `.claude/rules/` only to replace a line a lesson contradicts, update a path that moved, or merge duplicates. This serves the "keep the instructions clean" job without creating a second copy of each lesson. Never touching `CLAUDE.md` was rejected because that job is scored against the instruction files themselves.
