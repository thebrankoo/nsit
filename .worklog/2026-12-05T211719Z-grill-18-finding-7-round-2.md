# Grill #18 finding 7, round 2: fix it

## Their words

lets fix it since this plugin will be graded , maybe in efficency as well

## What I did

I read `user_prompt_submit` and `_bash_worked` again and found that `_covering` in `post_tool_use` only runs when a failed command was just fixed, so a normal Bash command reads the lessons once after the tool, not 2 to 3 times as I said earlier. I counted the passes per hook, and asked four design questions (scope, mechanism, test, issue and branch). I changed no code, opened no issue and made no branch.

## Files changed

none

## Where it stands

Waiting for them: they have to answer the four design questions before an issue is written or code is changed. The checked-out branch is still `feature/22-fixed-by-no-write`; the fix would go on its own branch from `main`.
