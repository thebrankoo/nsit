**Their words:**

yes

**What I did:**

- I wrote the agent brief for #61 following the triage skill's brief format and posted it as a comment on the issue, with the AI-triage disclaimer at the top.
- The brief says a failure keeps the main part of the raw command (worked out before newlines are collapsed), that `command_parts` skips heredoc bodies, that the `worked` command is kept the same way, and that ADR 0006 gets updated. It lists acceptance criteria (the long and short heredoc regressions, `cd && FOO=1`, heredoc text not matched by lesson regexes, repeat check, secrets, `./check`) and what is out of scope.
- I moved #61 from `needs-triage` to `ready-for-agent`; it now has `bug` and `ready-for-agent`.

**Files changed:** none in the repo (this log entry only; the brief draft is in my scratchpad).

**Where it stands:** done for triage. #61 is ready for an agent to pick up on a `feature/61-...` branch.
