**Their words:**

lets go with your recommendation

**What I did:**

- I posted an agent brief on #66. It says a command-scoped remind lesson shows once per session after a matching command runs, even when the command exits 0. It also says the lesson still shows next to every failure, and that ADR 0006 and the README Commands row get amended. The brief has acceptance criteria and an out-of-scope list.
- I added `ready-for-agent` and removed `needs-triage`. The labels are now bug, ready-for-agent and priority: P1.
- I ran `nsit skip`: the approval was a triage decision for this issue, and it is kept in the brief, not as a lesson.
- After the post, the nsit hook suggested that my `gh issue comment` command "fixed" an earlier failure: the `ls .out-of-scope` at the end of my first command. That is not a real fix, so I recorded no lesson.

**Files changed:** none (only this entry; the brief was written to a scratchpad file)

**Where it stands:** done. #66 is ready for an agent to pick up.
