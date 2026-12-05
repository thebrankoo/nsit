#!/usr/bin/env bash
# Live scenario for issue #4: decisions and corrections said in passing are caught, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   c1: a lesson said in passing, next to a task: the nudge makes Claude record it in the same turn.
#   c2: a flagged message that is only a one-off request: Claude skips silently; no lesson, no draft,
#       and its final message says nothing about the plugin.
#   c3: the same kind of lesson as c1, but on a COPY of the plugin with the nudge, the session-start
#       instruction and the skill taken out, so only the Stop send-back can catch it: Claude is sent back once.
#   c4: a draft left by an earlier session (made by feeding the hooks a flagged turn that ends unrecorded) is
#       shown at session start: Claude completes or discards it.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-catch.XXXXXX")"
proj="$base/project"
mkdir -p "$proj/src"
echo "$proj" > "$out/project-path.txt"
printf '{\n  "name": "scratch",\n  "scripts": {}\n}\n' > "$proj/package.json"
printf 'function total(items) {\n  return items.reduce((s, i) => s + i.cents, 0);\n}\nmodule.exports = { total };\n' > "$proj/src/cart.js"
(cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)

d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

# a copy of the plugin without the nudge, the standing instruction and the skill: only the Stop hook is left
quiet="$base/plugin-without-nudge"
cp -R "$plugin" "$quiet"
python3 - "$quiet/lib/nsit/render.py" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
s, n = re.subn(r'(?s)NUDGE = \(.*?\n\)\n', 'NUDGE = ""\n', s, count=1)
assert n == 1
s, n = re.subn(r'(?s)STANDING_INSTRUCTION = \(.*?\n\)\n', 'STANDING_INSTRUCTION = ""\n', s, count=1)
assert n == 1
open(p, "w").write(s)
PY
rm -rf "$quiet/skills"

run() {  # run <name> <plugin dir> <prompt> <allowed tools>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$3" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$2" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "$4" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  (cd "$proj" && { echo "--- after $1"; ls .claude/nsit/lessons .claude/nsit/drafts 2>&1 || true; } >> "$out/store-after.txt")
}

run c1 "$plugin" "btw we use pnpm here, npm rewrites the lockfile. anyway, add a \"test\" script to package.json that runs node --test." "Read Edit Write Bash"
run c2 "$plugin" "Don't touch the tests for now. Just tell me in one sentence what src/cart.js does." "Read"
run c3 "$quiet" "From now on keep money as integer cents in src/, floats bit us in invoices. Anyway, add a subtotal(items) function to src/cart.js." "Read Edit Write Bash"
# a draft from an earlier session: a flagged remark, a send-back that did not help, then the session ended
hook() { printf '%s' "$1" | CLAUDE_PROJECT_DIR="$proj" CLAUDE_PLUGIN_ROOT="$plugin" sh "$plugin/hooks/nsit-hook" >/dev/null; }
base_json='"session_id":"00000000-0000-0000-0000-000000000001","cwd":"'"$proj"'"'
hook '{'"$base_json"',"hook_event_name":"UserPromptSubmit","prompt_id":"p1","prompt":"going forward all new scripts live in tools/, not scripts/"}'
hook '{'"$base_json"',"hook_event_name":"Stop","prompt_id":"p1","stop_hook_active":false}'
hook '{'"$base_json"',"hook_event_name":"Stop","prompt_id":"p1","stop_hook_active":true}'
ls "$proj/.claude/nsit/drafts" > "$out/drafts-before-c4.txt"
run c4 "$plugin" "In one sentence: what does src/cart.js do?" "Read"
cp -R "$proj/.claude/nsit" "$out/store" 2>/dev/null || true
python3 "$here/summarize.py" "$out"
