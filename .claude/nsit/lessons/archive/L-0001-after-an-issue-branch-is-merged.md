---
id: "L-0001"
status: "ended"
mode: "block"
rule: "After an issue branch is merged into main, push main to origin as part of finishing the issue."
why: "The person asks to push main after every issue merge, so finishing an issue includes the push."
source: {"by": "user", "time": "2026-12-07T16:40:28Z", "session": "8e5dc85f-af13-4ac0-880c-878c78bf5367", "words": "Push it"}
scope: {"paths": [], "commands": ["^git merge --no-ff"], "tasks": ["merge", "push", "issue"]}
until: null
anchors: []
violations: 2
supersedes: null
ended: {"reason": "the person asked to end it: block mode refused the very git merge --no-ff it means to follow", "by": "claude", "time": "2026-12-07T19:01:47Z"}
---

# L-0001: After an issue branch is merged into main, push main to origin as part of finishing the issue.

## Rule

After an issue branch is merged into main, push main to origin as part of finishing the issue.

## Why

The person asks to push main after every issue merge, so finishing an issue includes the push.

## Where it came from

Said by the person at 2026-12-07T16:40:28Z in session 8e5dc85f-af13-4ac0-880c-878c78bf5367: "Push it"

## Where it applies

Commands: `^git merge --no-ff`
Tasks: `merge`, `push`, `issue`

## Ends when

No end condition: it applies until it is ended or replaced.

## Ended

At 2026-12-07T19:01:47Z, by Claude, with `nsit end`: the person asked to end it: block mode refused the very git merge --no-ff it means to follow
