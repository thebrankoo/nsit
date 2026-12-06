**Their words:**

log all of these issues in one separate ticket so i can come back to them and refine them

**What I did:**

- I opened issue #29, labelled `needs-triage`, holding all the findings from #28 in one ticket.
- The ticket has 12 items:
  - 8 gaps that each have a test failing on purpose (`expectedFailure`), each with what was seen, the test that shows it, a proposed fix and what is still to decide;
  - 4 notes without a failing test: the uncapped gate refusal, the size of `nsit list`, huge messages, and the suite's run time.
- I commented on #28 pointing to #29.

**Files changed:** none in the code. Only this entry.

**Where it stands:** Done. The findings wait in #29 for them to refine and split. Branch `feature/28-acceptance-and-scale-tests` is still not merged, waiting for their review.
