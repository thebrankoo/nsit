**Their words:**

/mattpocock-skills:ask-matt i want to create relevant security tests. They need to go with edge cases and cover all other common use cases. Give me flow for that

**What I did:**

- I read the SKILL.md files for tdd, grill-with-docs, to-spec, to-tickets, implement, research and code-review, so the flow describes what those skills actually do.
- I looked at what the repo already covers: ADR 0005 and `tests/test_secrets.py` (secrets), `tests/test_edge_cases.py` and issue #28 (edge cases, with findings kept as `expectedFailure` tests).
- I grepped `solution/` for subprocess calls, compiled regexes and file writes, to list the likely attack surfaces as starting points for the grilling. I didn't test any of them, so they aren't findings.
- I gave the person a flow: grill the threat model, write the spec and tickets (one per surface), implement each ticket as characterisation tests (red ones become `expectedFailure` plus a fix issue), then code-review and retro.

**Files changed:** none (only this log entry)

**Where it stands:** done. The question is answered, and the next step is theirs: start `/grill-with-docs` on the threat model.
