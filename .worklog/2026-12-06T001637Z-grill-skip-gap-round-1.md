**Their words:**

/mattpocock-skills:grill-with-docs skip-gap fix

**What I did:**

I loaded the grilling and domain-modeling skills and read `GLOSSARY.md`, ADRs 0004 and 0005, and the skip, prompt and stop code in the plugin.
I found that `nsit skip` keeps only Claude's reason, not the person's words, and the turn's text is cleared at every session start, so no skipped remark survives into a later session.
In the iOS-only trial's saved state, the background judge had said LESSON, and Claude skipped anyway; the skip won.
I asked round 1 of the design questions (8 questions, each with my recommendation): where skipped remarks are kept, which are kept, how a repeat is recognised, what Claude is told, when it triggers, how many are kept, names for the glossary, and how we test it.

**Files changed:** none

**Where it stands:** waiting for them to answer round 1.
