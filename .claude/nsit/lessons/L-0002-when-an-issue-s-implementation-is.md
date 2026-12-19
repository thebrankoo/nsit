---
id: "L-0002"
status: "active"
mode: "remind"
rule: "When an issue's implementation is done, run the full test suite (cd tests && python3 -m unittest discover -s . -p 'test_*.py') and ./check; merge its branch into main with --no-ff only if every test passes, ./check is green and it is reviewed, then push main and close the issue, without asking again."
why: "main only receives finished issues, and ./check does not run the tests/ suite, so a failing test could otherwise land on main."
source: {"by": "user", "time": "2026-12-07T21:09:55Z", "session": "37c467de-fbcf-4fb1-b1d9-00a461e2c3f7", "words": "make sure all tests are passing befor merging to main"}
scope: {"paths": [], "commands": [], "tasks": ["implement", "merge", "push", "issue", "ticket"]}
until: null
anchors: []
violations: 1
supersedes: null
---

# L-0002: When an issue's implementation is done, run the full test suite (cd tests && python3 -m unittest discover -s . -p 'test_*.py') and ./check; merge its branch into main with --no-ff only if every test passes, ./check is green and it is reviewed, then push main and close the issue, without asking again.

## Rule

When an issue's implementation is done, run the full test suite (cd tests && python3 -m unittest discover -s . -p 'test_*.py') and ./check; merge its branch into main with --no-ff only if every test passes, ./check is green and it is reviewed, then push main and close the issue, without asking again.

## Why

main only receives finished issues, and ./check does not run the tests/ suite, so a failing test could otherwise land on main.

## Where it came from

Said by the person at 2026-12-07T21:09:55Z in session 37c467de-fbcf-4fb1-b1d9-00a461e2c3f7: "make sure all tests are passing befor merging to main"

## Where it applies

Tasks: `implement`, `merge`, `push`, `issue`, `ticket`

## Ends when

No end condition: it applies until it is ended or replaced.
