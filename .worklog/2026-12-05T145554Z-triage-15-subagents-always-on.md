# Triage #15: subagents never see always-on lessons

## Their words

lets do ticket 15

(Sent through the `/mattpocock-skills:triage` command.)

## What I did

I started `/triage` for #15 and read the issue. It is "Subagents never see always-on lessons", labelled `needs-triage`, part of #1, with no comments. I read `GLOSSARY.md`, the issue-tracker doc, the spec in #1 and `verifier/docs/research.md`. I also read the hook prototype's findings on the `prototype/hook-probes` branch. I searched `solution/` and the docs for any `SubagentStart` handling and found none. `solution/hooks/hooks.json` doesn't register that event. The spec's story 26 only covers scoped lessons for subagents, and the tests cover only those.

I have not checked the claim that `SubagentStart` `additionalContext` reaches the subagent. The prototype only saw the event fire with `agent_id` and `agent_type`. The claim that it injects context comes from the docs, which I did not read.

I gave a recommendation in chat and am waiting for their direction. I did not change a label, post a comment or close anything on the issue.

## Files changed

none (apart from this log entry)

## Where it stands

Waiting for them. My recommendation is `enhancement` and `ready-for-agent`. That rests on one decision: inject the always-on digest on `SubagentStart`, instead of documenting the gap in the README. The injection claim still needs checking first.
