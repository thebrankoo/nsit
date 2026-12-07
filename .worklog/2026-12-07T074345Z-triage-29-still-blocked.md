**Their words:**

/mcp (their own command; output: "Failed to reconnect to plugin:github:github")

use gh command for fetching

**What I did:**

- I tried `gh issue view 29` twice more, once with `--json` and once with `--repo thebrankoo/nsit --comments`. Both failed, because the auto-mode safety check returned no verdict. `date` ran fine again.
- I still haven't seen issue #29, so I made no triage recommendation. I changed no labels, posted no comments and closed nothing.

**Files changed:** none (besides this entry)

**Where it stands:** blocked. The `gh` calls are being stopped by the safety check, not by `gh` or GitHub itself. They need a retry once the check recovers, or the user running `gh issue view 29 --comments` with `!`.
