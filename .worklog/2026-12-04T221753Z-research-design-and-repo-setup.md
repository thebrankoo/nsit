# Research, design grilling and repo setup

## Their words

This is the first entry, so it holds every message from the session so far (slash commands written as typed).

- /mattpocock-skills:research Do a research and propose couple of most efficient solutions for designing this claude plugin. Repo structure and what needs to be done is in readme file in this reop https://github.com/proxify-hackathons/never-say-it-twice-starter . Solutions will be scored and must be efficient against this How it's scored
  We score every entry automatically, the same way. Your plugin plays unseen versions of the scenarios, three tries each, then a longer project from start to end. A model then reads what your plugin kept and checks that it says why, where it came from, and where it applies.
- /mattpocock-skills:ask-matt i want to ask questions and figure out best seolution and details for this problem. which flow to use?
- but i still want to ask details about each design and maybe come up with more efficient solution
- in each solution how would storage of rules and data look like
- /effort medium
- give me difference in A and D . When is each file loaded, how does it impact context, when is .claude loaded. Explain in simple techical english
- it's clear A is better here. Now does each solution have the same way of detecting events which pluging should perform an action? how can we make hooks as reliable as possible and reduce probability of missing anything?
- /effort high
- /compact
- /mattpocock-skills:grill-with-docs settle the design: A, B or C, the format of a kept lesson, which hooks, and how rules end and get enforced.
- q1 yes q2 a q3 why do you think this's a good practice for format? is it a good idea to think of keeping format as short as possible with text in it? q4 explain difference between A and C with pros and cons q5 yes q6 and other yes
- q3 yes  q4 yes q11 present me cople of ways for injecting with pros and cons q12 yes q13 yes q14 got confitmation python3 is available
- q11 yes q15 yes q16 lets present couple of options for resolving this  q17 yes q18 yes
- q16 yes
- yes, do the repo setup

## What I did

- A helper research agent read the starter repo and the Claude Code plugin and hook docs, and wrote `docs/research/never-say-it-twice-plugin-design.md`. It proposed three designs (A: hook-driven lesson ledger, B: render into CLAUDE.md and rules files, C: background model curator).
- I answered the user's questions on storage, file loading and context cost (A against a fourth option, D), and how to detect events reliably.
- I ran a grilling session. The user chose Design A and settled the lesson format, the hooks, how lessons are shown, enforcement (remind, gate, block), end conditions and staleness, failure lessons, task scope, secrets, contradictions and duplicates, and editing CLAUDE.md.
- I wrote `GLOSSARY.md` and ADRs 0001 to 0003 to record these decisions.
- I set up the repo from the starter kit on a new branch `setup/starter`:
  - copied `check`, `try-plugin`, `.claude/settings.json`, `.worklog/README.md`, `.claude-plugin/marketplace.json` (owner set to thebrankoo) and `solution/.claude-plugin/plugin.json`;
  - put the starter's CLAUDE.md first, with the work-log block unchanged, and the user's Agent skills section below it;
  - saved the challenge README as `docs/challenge-brief.md`, because the root README must be the user's own.

## Files changed

- CLAUDE.md
- GLOSSARY.md
- docs/adr/0001-hook-driven-lesson-ledger.md
- docs/adr/0002-fix-instructions-never-append.md
- docs/adr/0003-just-in-time-injection-with-gate.md
- docs/research/never-say-it-twice-plugin-design.md
- docs/challenge-brief.md
- check, try-plugin
- .claude/settings.json
- .claude-plugin/marketplace.json
- solution/.claude-plugin/plugin.json
- .worklog/README.md, this entry
- .gitignore

## Where it stands

Repo setup done on branch `setup/starter`. Next come a prototype to test the hook mechanics we haven't checked yet, then the spec and tickets. Waiting for the user to start that.
