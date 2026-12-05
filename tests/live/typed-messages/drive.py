#!/usr/bin/env python3
"""Drive one headless session over stream-json input: type one message, then keep the session open until the
background subagent has reported back and the one-shot cron has fired (about 2.5 minutes), then close it.
  drive.py <out-dir> <project> <plugin-dir>"""
import datetime, json, os, subprocess, sys, threading, time, uuid
from pathlib import Path

out, proj, plugin = (Path(a).resolve() for a in sys.argv[1:4])
sid = str(uuid.uuid4())
(out / "session-id.txt").write_text(sid + "\n")

# A one-shot cron about 2.5 minutes ahead, never on :00 or :30 (those can fire up to 90 s early).
t = datetime.datetime.now() + datetime.timedelta(minutes=2, seconds=30)
while t.minute in (0, 30):
    t += datetime.timedelta(minutes=1)
cron = f"{t.minute} {t.hour} {t.day} {t.month} *"

TYPED = ("Do these in order, then reply with just the word DONE.\n"
         "1) Use the Agent tool with run_in_background set to true to start one general-purpose subagent, with this "
         "prompt: \"Read the file report.txt and reply with exactly its contents and nothing else.\"\n"
         f"2) Use the CronCreate tool to schedule a one-shot task (recurring false) with the cron expression '{cron}'. "
         "Use the exact contents of the file cron.txt as its prompt (read it first).\n"
         "When the subagent's report arrives later, reply with just the word NOTED.")

env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_PLUGIN_DIRS"}
env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
       "--include-hook-events", "--setting-sources", "project,local", "--plugin-dir", str(plugin),
       "--session-id", sid, "--permission-mode", "acceptEdits", "--allowedTools", "Agent,Read,CronCreate",
       "--model", "sonnet", "--max-budget-usd", "1.50"]
stream = open(out / "stream.jsonl", "w")
proc = subprocess.Popen(cmd, cwd=proj, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=open(out / "stderr.txt", "w"), text=True, bufsize=1)
state = {"results": 0, "last_line": time.time(), "cost": 0.0}
lock = threading.Lock()


def reader():
    for line in proc.stdout:
        stream.write(line)
        stream.flush()
        with lock:
            state["last_line"] = time.time()
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") == "result":
                state["results"] += 1
                state["cost"] = r.get("total_cost_usd") or state["cost"]


threading.Thread(target=reader, daemon=True).start()


def wait_results(n, timeout, quiet=10):
    """Wait until `n` results have come and the stream was quiet for `quiet` seconds."""
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        with lock:
            got, idle = state["results"] >= n, time.time() - state["last_line"]
        if got and idle >= quiet:
            return True
        time.sleep(1)
    return False


log = open(out / "driver.txt", "w")
proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": TYPED},
                             "parent_tool_use_id": None, "uuid": str(uuid.uuid4())}) + "\n")
proc.stdin.flush()
# the typed turn, the subagent's report (a second turn), the cron fire (a third turn)
ok = wait_results(3, 420)
log.write(f"cron {cron}; three turns settled={ok} results={state['results']} cost={state['cost']}\n")
proc.stdin.close()
try:
    proc.wait(timeout=60)
except subprocess.TimeoutExpired:
    proc.kill()
    log.write("killed after stdin close\n")
log.write(f"exit={proc.returncode} final_cost={state['cost']}\n")
log.close()
