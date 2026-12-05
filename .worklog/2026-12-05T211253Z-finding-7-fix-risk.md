# Finding 7: is the fix risky?

## Their words

i want to make this bulletproof, will fix be risky and cause regerssion?

## What I did

I read `Store.scrub`, `Store.record_violation`, `_count`, `post_tool_use` and `_bash_worked` to see which steps write lesson files in the middle of a hook. I answered that a fix limited to `pre_tool_use` is low risk, and that one for `post_tool_use` or a cache inside `Store` is not. I changed no code.

## Files changed

none

## Where it stands

Waiting for them: they have not said whether to drop finding 7, fix it for `pre_tool_use` only, or fix it fully.
