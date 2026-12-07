**Their words:** go

**What I did:** I published the breakdown I'd proposed to GitHub:
- Parent issue #54 for the race tests already written.
- Six fix issues as its sub-issues, all labelled `ready-for-agent`:
  - #55: an ended lesson stays ended (R1)
  - #56: drafts from two sessions (R2)
  - #57: an idle session is cleaned up once (R3)
  - #58: a changed lesson is shown again (R4)
  - #59: no temp file left behind (R6)
  - #60: an always-on lesson from another session (R5)

I set GitHub's native blocking edges: every fix issue is blocked by #54, and #60 is also blocked by #58. I checked that the sub-issue list and #60's blockers are as intended. I renamed the local branch to `feature/54-sessions-race-tests`. Nothing is committed.

**Files changed:** none (GitHub issues only, plus the branch rename).

**Where it stands:** done. The next step is #54 itself: commit the tests, review, and merge into `main`. That waits for the person.
