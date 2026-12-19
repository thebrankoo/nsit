# Hive rules

- The plugin code lives in `solution/` (`bin/`, `hooks/`, `lib/`, `skills/`); tests live in `tests/` and use Python `unittest`.
- `tests/ACCEPTANCE.md` maps each requirement to the tests that hold it: keep it in step when adding or changing tests for a requirement.
- One issue, one branch: `feature/<issue-number>-<few-words>` off `main`. `main` only receives finished issues, merged with `git merge --no-ff`.
- Issues and specs are GitHub Issues on thebrankoo/nsit, managed with `gh`.
- Read `GLOSSARY.md` and the ADRs in `docs/adr/` that touch the area before changing it; use the glossary's terms.
- Everything the plugin writes goes under `.claude/nsit/` in the project; nothing goes to the home folder, and the store never follows symlinks (ADR 0011).
- The plugin has no server and no API key; the only thing that leaves the machine is the background model check.
- Keep `README.md` accurate when behaviour, commands or written files change.
- Never edit, rename or delete existing `.worklog/` entries.
