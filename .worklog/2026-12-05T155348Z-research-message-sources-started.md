**Their words:**
/mattpocock-skills:research can you investigate if there's a deterministic way of tell which message is from which source e.g. from user, from agent, from subagent etc

**What I did:**
- I started one background research agent (general-purpose). Its brief: check primary sources (the Claude Code hooks docs, the anthropics/claude-code repo, the installed Claude Code binary's strings, and only the shapes of the maintainer's transcripts, never their content) for a reliable signal that tells a typed message apart from a subagent report, a peer session, a scheduled or `/loop` run, auto-continuation and the other sources, both at `UserPromptSubmit` and at `Stop`. It may run cheap live probes, under $2 in total.
- I told it to write the findings to `docs/research/message-sources.md`, next to the existing research note, with each claim cited and tagged, and not to change plugin code, commit, or write a work-log entry.
- I passed it what the earlier probe found, so it checks those findings instead of starting over.
- It has not reported back yet.

**Files changed:** none so far (the agent will write docs/research/message-sources.md)

**Where it stands:** Not finished: the research agent is still running. The choice of how #16 tells messages apart is on hold until its findings are in.
