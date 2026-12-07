#!/usr/bin/env bash
# Live scenario for issue #5: the background model check, with real Claude (and the real Haiku judge).
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   j1: a lesson said in passing (no phrase pattern matches it) next to a task of several steps: the judge says
#       LESSON while Claude works; at Stop Claude is sent back once and records the lesson.
#   j2: a one-off request: the judge says NONE; nothing is sent back, nothing recorded or drafted.
#   j3: the same message as j1, with a judge that fails (NSIT_JUDGE='exit 1'): no verdict; Stop stays silent,
#       the hooks still return at once.
#   j4: the same message as j1 in a turn too short for the judge to finish: Stop has no verdict yet and stays
#       silent; the verdict arrives afterwards and the next message turns the remark into a draft.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-judge.XXXXXX")"
echo "$base" > "$out/base-path.txt"

d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

fresh() {  # fresh <name>: a new scratch project, its path in $proj
  proj="$base/$1"
  mkdir -p "$proj/src"
  printf '{\n  "name": "scratch",\n  "scripts": {}\n}\n' > "$proj/package.json"
  printf 'function total(items) {\n  return items.reduce((s, i) => s + i.cents, 0);\n}\nmodule.exports = { total };\n' > "$proj/src/cart.js"
  (cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)
}

run() {  # run <name> <prompt> <allowed tools> [env assignments...]
  local name="$1" prompt="$2" tools="$3"; shift 3
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$name.session-id"
  local t0; t0="$(python3 -c 'import time; print(time.time())')"
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS "$@" CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$prompt" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "$tools" --max-turns 14 --max-budget-usd 1.00 \
      > "$out/$name.stream.jsonl" 2> "$out/$name.stderr.txt") || echo "claude exited $?" >> "$out/$name.stderr.txt"
  python3 -c "import time; print('%.1f s wall clock' % (time.time() - $t0))" > "$out/$name.wall.txt"
  { echo "--- right after $name"; ls "$proj/.claude/nsit/lessons" "$proj/.claude/nsit/drafts" "$proj/.claude/nsit/.state" "$proj/.claude/nsit/.state/"*/ 2>&1 || true; } >> "$out/store-after.txt"
  sleep 12  # a judge may still be running after the session ended
  { echo "--- 12 s later"; for f in "$proj/.claude/nsit/.state/"*/judge-*.json; do [ -e "$f" ] && { echo "$f"; cat "$f"; echo; }; done; true; } >> "$out/store-after.txt"
  cp -R "$proj/.claude/nsit" "$out/store-$name" 2>/dev/null || true
}

fresh j1
run j1 "The staging box resets every night, so the seed data is gone by morning. Anyway: add a subtotal(items) function to src/cart.js that sums price in cents like total() does, check the file with node --check, then show me the final file." "Read Edit Write Bash"
fresh j2
run j2 "Add a one-line comment above total() in src/cart.js saying what it does, then run node --check on the file." "Read Edit Write Bash"
fresh j3
run j3 "The staging box resets every night, so the seed data is gone by morning. Anyway: add a subtotal(items) function to src/cart.js that sums price in cents like total() does, check the file with node --check, then show me the final file." "Read Edit Write Bash" NSIT_JUDGE="exit 1"
fresh j4
run j4 "The staging box resets every night, so the seed data is gone by morning. Anyway, reply with just the word ok." "Read"
# the next message settles the previous turn: the verdict that came late makes it a draft
run j4b "In one sentence: what does src/cart.js do?" "Read"
python3 "$here/summarize.py" "$out"
