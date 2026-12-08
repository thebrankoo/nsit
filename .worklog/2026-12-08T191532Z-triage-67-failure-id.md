# Triage #67: failure lesson refused for a missing id

## Their words

/mattpocock-skills:triage 67

## What I did

I read issue #67, ADR 0006, the glossary and #64/#66, then read the `nsit add` path (`cli.py`, `lesson.py`, `failures.py`).
I reproduced the bug myself with a throwaway script in the scratchpad: `npm test` fails (F-0001 kept), `node --test` makes no offer, and `nsit add` with `source.by: failure` and no `from_failure` is refused for a missing id.
I gave a recommendation (bug, ready-for-agent) and asked for direction before labelling or commenting. I changed nothing on GitHub.

## Files changed

none (only this entry; the repro script is in the scratchpad, outside the repo)

## Where it stands

Waiting for them: confirm the recommendation and the open design choices, then I post the agent brief and set the labels.
