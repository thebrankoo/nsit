#!/usr/bin/env bash
# Live scenario for issue #6: lessons come up only where they apply, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   s1: reads a shipping file, then a billing file: the billing lesson must come up after the billing Read only.
#   s2: a message with a task keyword: the task lesson comes up, and Claude uses it.
#   s3: a message without one: nothing comes up.
#   s4: a subagent reads a billing file after the main agent did: it is told the lesson again.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
proj="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-scoped.XXXXXX")/project"
echo "$proj" > "$out/project-path.txt"
mkdir -p "$proj/src/billing" "$proj/src/shipping"
printf 'function subtotal(items) {\n  return items.reduce((s, i) => s + i.price, 0);\n}\nmodule.exports = { subtotal };\n' > "$proj/src/billing/cart.js"
printf 'function quote(weightKg) {\n  return weightKg * 4;\n}\nmodule.exports = { quote };\n' > "$proj/src/shipping/rates.js"
(cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)

# isolation: no CLAUDE.md or .claude/ in any parent folder of the project
d="$(dirname "$proj")"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

# two lessons, recorded the way Claude would record them
add() { (cd "$proj" && "$plugin/bin/nsit" add >/dev/null); }
add <<'JSON'
{"rule": "Billing code keeps money as integer cents, never floats.", "why": "Float rounding put wrong totals on invoices.",
 "source": {"by": "user", "words": "billing keeps money as integer cents"}, "scope": {"paths": ["src/billing/**"]}}
JSON
add <<'JSON'
{"rule": "Every refund note must state the 30 day refund window.", "why": "Support promised it to customers.",
 "source": {"by": "user", "words": "refund notes must state the 30 day window"}, "scope": {"tasks": ["refund", "invoice"]}}
JSON

run() {  # run <name> <prompt> <allowed tools>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  # every session starts from a fresh .state/, so the shown-once record is per session
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$2" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "$3" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
}

run s1 'Read src/shipping/rates.js, then read src/billing/cart.js. Say in one short sentence each what they do. Do not edit anything.' "Read Glob Grep"
run s2 'Write a one-sentence refund note for the customer invoice page. Do not read or edit any files.' "Read"
run s3 'In one sentence, what is a good name for a function that adds two numbers? Do not read or edit any files.' "Read"
run s4 'Read src/billing/cart.js yourself. Then use the Agent tool to start one subagent that reads src/billing/cart.js and reports its one-sentence purpose. Do not edit anything.' "Read Glob Grep Agent"
python3 "$here/summarize.py" "$out"
