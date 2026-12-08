**Their words:**

> make another demo recording. It should be video of a real usage with real prompts and real messages from claude session. you can first run real session and then you cna use it's prompts. outputs etc to form up to 3 min video. @../nsit-demo-shop/ this is demo project

> if needed remove current plugin lession info and data and start from begining in demo project

> demo should cover all cases from acceptance criteria

**What I did:**

- I installed tmux, asciinema, agg and ffmpeg with Homebrew. I also made a Python venv with Pillow in my scratchpad for the caption cards.
- I backed up the demo project to a tarball in my scratchpad and saved its old `main` tip as branch `backup/main-before-take2`. Then I reset `main` to the first commit (so `feature/redesign` is unmerged again) and removed `.claude/` (the old lessons). I added one commit with a `CLAUDE.md` line naming `src/payments/`, so that renaming the folder gives an instruction line to fix.
- I wrote a driver script that starts a real interactive Claude session through `try-plugin` in tmux, records it with asciinema, types the prompts and approves permission prompts. I also wrote a post-production script that only remaps time in the recording (every printed byte kept, in order), renders it with agg and adds captions with ffmpeg.
- My first run was cut short at the folder-trust dialog. When the person asked to cover all acceptance cases, I stopped it.
- I started a second, longer run covering the job-level scenarios in `tests/ACCEPTANCE.md` (six jobs plus never keeping a secret), over two Claude sessions with 16 real prompts. It is running.

**Files changed:** none in this repo. In `../nsit-demo-shop`: `main` reset, `.claude/` removed, `CLAUDE.md` given one more line (committed there). The recording session itself is changing files there as it runs.

**Where it stands:** not finished. The real session is still recording; the cut and the video come next.
