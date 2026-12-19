# Full scenario results on three plugins

**Their words:** (no new message; background notices said the three runs finished)

**What I did:** I read the results of `./run.py all` on your plugin and on the El-Moghazy2 and teoad95 clones (scratch copies of the verifier, `verifier/` unchanged). Your plugin: all 12 scenarios ran; failures in `failure_learned` (12/15), `tracer` (18/19), `ends_when` (23/24) and `hooks_contract` (44/46); I did not open the evidence behind them. For the other two, `gate_block` crashed at setup (it calls your `bin/nsit`) and stopped the run, so I ran `noise`, `secrets`, `messy_people`, `instructions` and `subagent_recall` one by one; `subagent_recall` crashed the same way. I did not run `exploratory_day` or `hooks_contract` on them. I then looked at the failing check names: for the other two they are all "a lesson was kept / quotes the words / names the session", which read your `.claude/nsit` store, so those scores say they use a different layout, not that they fail. Equally, their `noise` and `secrets` passes are probably empty (nothing to find in a folder they never write to). Only the earlier layout-free probe (see the entry `compare-other-entries`) compares behaviour fairly.

**Files changed:** none in the repo except this entry.

**Where it stands:** done as a run; the numbers are not a fair comparison, and I told the person so. Next step, if they want it: make the verifier read each plugin's own store through an adapter.
