**Their words:**

/mattpocock-skills:research can you investigate what are most realistic seacurity tests for this project and list them in one separate ticket which will i use to grill details for each one of those

**What I did:**

- I read the issue-tracker and triage-label conventions, the format of the existing notes in `docs/research/`, and the style and labels of issues #28 and #29.
- I started a background research agent. Its job is to trace where untrusted input enters the plugin and check the platform facts against primary sources (Claude Code, Python and git docs). It may also run cheap local probes in the scratchpad, with no paid model calls. It will rank realistic security-test candidates, each with open questions for grilling, and write them to `docs/research/security-tests.md`. It was told not to touch any other file, commit, or open issues.
- It hasn't reported back yet. Once it does, I'll read the file and open one GitHub ticket that lists the candidates.

**Files changed:** none yet (the agent will write `docs/research/security-tests.md`)

**Where it stands:** not finished. I'm waiting for the research agent, then I'll write the ticket.
