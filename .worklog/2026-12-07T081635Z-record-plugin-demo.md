# Record a demo video of the plugin on a dummy project

## Their words

- "right now we have inital version....can you launch separate terminal session, create some dummy project in ~/Projects and record a demo of this plugin used on dummy project. Demo should be showing each feature. After each feature it should
  show some special cases that occur during the work. It should last for maximum of 3 minutes. SInce there will be no voice add text overlay with waht is being demoed at the moment. explanation text shouldn't cver main view"
- "i gave permissions to iterm2 so conitineu"
- "i do not need slack...i just need you to create final demo file in local dummy prodject folder so i can send it and upload it as i wish"

## What I did

- I read the README, glossary, test harness and acceptance notes to learn what the plugin does and how its hooks are called.
- I created the dummy project `~/Projects/nsit-demo-shop` (a small Node shop with its own git repo, a `feature/redesign` branch and a `CLAUDE.md`).
- I wrote the recording tools in `~/Projects/nsit-demo-tools`: a script that rebuilds the dummy project, a driver `demo.py`, a native caption bar (Swift) and `record.sh`.
- The driver runs the plugin's real hook dispatcher and `nsit` CLI on the dummy project, and runs real `npm`, `git` and the `CLAUDE.md` edit. Claude's own words and tool choices are scripted. The title card says so.
- The tour shows 7 features, each followed by special cases: catching a decision (a one-off request ignored, a send-back when Claude forgets), scoped recall (silent elsewhere, subagents), gate and block (retry, `--no-verify`), failure lessons (the same mistake a session later), end conditions (merge, moved code), consistency (conflict refused then superseded, `CLAUDE.md` fixed in place) and secret redaction.
- The Terminal.app and shell attempts to record failed for lack of Screen Recording permission. After the person gave it to iTerm2, I recorded from an iTerm2 window. The captions are in a separate window below the terminal, so they never cover it.
- I checked the result by pulling frames out of the finished video. The video is 175 s long. It was recorded from a full run of the plugin on the dummy project.
- I added an iTerm2 dynamic profile `~/Library/Application Support/iTerm2/DynamicProfiles/nsit-demo.json` for the recording window.
- I copied the final video to `~/Projects/nsit-demo-shop/nsit-demo.mov`, as the person asked. I did not upload or post it anywhere.
- No helper agents were used. I did not change the plugin or commit anything.

## Files changed

- In this repo: only this work-log entry.
- Outside the repo: `~/Projects/nsit-demo-shop/` (new, includes `nsit-demo.mov`), `~/Projects/nsit-demo-tools/` (new), and the iTerm2 profile named above.

## Where it stands

Done. The recording uses patterns only (`NSIT_JUDGE=off`), so the background model check is not shown. Re-recording rebuilds the dummy project from scratch, so copy `nsit-demo.mov` out first or it is deleted.
