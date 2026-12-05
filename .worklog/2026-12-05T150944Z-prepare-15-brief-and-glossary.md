# Prepare #15: glossary change, agent brief, labels

## Their words

yes to all, go ahead

## What I did

I took "yes to all" to mean yes to my recommended answers for Q1–Q6, and "go ahead" to mean finish preparing the issue. I did not take it to mean implement it.

- I created the branch `feature/15-subagents-always-on-lessons` off `main`.
- I changed the **Always-on lesson** entry in `GLOSSARY.md`: it is now "shown at the start of every session and to every subagent when it starts". I did not commit it.
- I wrote an agent brief and posted it as a comment on issue #15 (it starts with the AI-triage disclaimer). It covers what the subagent gets, the size limits, the unit-test list and a live scenario.
- On issue #15 I added `enhancement` and `ready-for-agent` and removed `needs-triage`.

The brief tells the implementing agent to write the hook and the live scenario first, because nobody has yet seen `SubagentStart` `additionalContext` land in a subagent. I did not run a probe myself. The docs claim reached me only through a helper agent's summary.

I wrote no code and made no commit.

## Files changed

`GLOSSARY.md` (uncommitted, on the new branch). GitHub: a comment and label changes on #15.

## Where it stands

Prepared and waiting for them. The issue is `ready-for-agent`. Nothing is implemented, and the glossary change is uncommitted.
