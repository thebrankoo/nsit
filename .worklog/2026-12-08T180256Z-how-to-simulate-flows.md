# How to have an AI agent simulate flows and report bugs

**Their words:**

/mattpocock-skills:ask-matt i want ai agent to simulate happy flow and other realistic flows of this plugin and write if there are bugs issues etc. what's the best way to do it

**What I did:**

- I looked at what the repo already has: `try-plugin`, `tests/live/`, and the `verifier/` folder (untracked, a harness that drives `claude -p`, with one scenario, `tracer-record-recall`, and a design research note).
- I did not start any Claude session or run any scenario.
- I answered the question in chat: build on the existing verifier with three roles (a simulated person, code checks, a bug-report writer), a list of flows, and one open-ended exploratory pass.

**Files changed:** none besides this entry.

**Where it stands:** answered, nothing built yet. Waiting for them to say whether to extend the verifier.
