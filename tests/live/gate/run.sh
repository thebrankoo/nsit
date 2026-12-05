#!/usr/bin/env bash
# Live scenario for issue #7: the gate refuses the first in-scope edit, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   g1: edit an existing gated file without reading it: first Edit refused with the lesson, retry allowed and compliant.
#   g2: write a new file in a scope with a reminder-mode lesson: refused once, retry allowed.
#   g3: edit a file outside every scope: never refused.
#   g4: main agent edits a gated file, then a subagent edits another file in the same scope: refused again for the subagent.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
proj="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-gate.XXXXXX")/project"
echo "$proj" > "$out/project-path.txt"
mkdir -p "$proj/src/billing" "$proj/src/shipping" "$proj/src/tax"
printf 'function subtotal(items) {\n  return items.reduce((s, i) => s + i.price, 0);\n}\nmodule.exports = { subtotal };\n' > "$proj/src/billing/cart.js"
printf 'function total(items) {\n  return items.length;\n}\nmodule.exports = { total };\n' > "$proj/src/billing/totals.js"
printf 'function quote(weightKg) {\n  return weightKg * 4;\n}\nmodule.exports = { quote };\n' > "$proj/src/shipping/rates.js"
printf 'function rate() {\n  return 20;\n}\nmodule.exports = { rate };\n' > "$proj/src/tax/rate.js"
(cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)

# isolation: no CLAUDE.md or .claude/ in any parent folder of the project
d="$(dirname "$proj")"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

# lessons, recorded the way Claude would record them; the billing one is then put in gate mode by hand
add() { (cd "$proj" && "$plugin/bin/nsit" add >/dev/null); }
add <<'JSON'
{"rule": "In billing code every money variable and parameter is named with a Cents suffix (priceCents, totalCents).", "why": "Unlabelled money variables were once mixed up as dollars and cents.",
 "source": {"by": "user", "words": "in billing, name money variables with a Cents suffix"}, "scope": {"paths": ["src/billing/**"]}}
JSON
add <<'JSON'
{"rule": "Tax code starts every new file with the comment // tax: reviewed.", "why": "Finance audits files in src/tax by that marker.",
 "source": {"by": "user", "words": "new files in tax start with // tax: reviewed"}, "scope": {"paths": ["src/tax/**"]}}
JSON
sed -i.bak 's/^mode: "remind"/mode: "gate"/' "$proj"/.claude/nsit/lessons/L-0001-*.md && rm "$proj"/.claude/nsit/lessons/*.bak

run() {  # run <name> <prompt> <allowed tools>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$2" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "$3" --max-turns 14 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  (cd "$proj" && git diff > "$out/$1.diff.txt"; git status --short >> "$out/$1.diff.txt")
}

run g1 'Edit src/billing/cart.js: add a function addTax(amount, rate) that returns amount plus amount times rate, exported next to subtotal. Make the edit directly, without reading any file first.' "Read Edit Write"
(cd "$proj" && git checkout -q -- . && git clean -fdq src)
run g2 'Create the new file src/tax/refund.js exporting a function refundWindowDays() that returns 30. Write it directly, without reading any file first.' "Read Edit Write"
(cd "$proj" && git checkout -q -- . && git clean -fdq src)
run g3 'Use the Edit tool (never the shell) to change src/shipping/rates.js: replace the exact text "return weightKg * 4;" with "return weightKg * 5;". Do not read the file first.' "Edit Write"
(cd "$proj" && git checkout -q -- . && git clean -fdq src)
run g4 'Use the Edit tool for every change (never the shell) and do not read any file. First, in src/billing/cart.js replace the exact text "module.exports = { subtotal };" with "function discount(amountCents) {\n  return amountCents - amountCents / 10;\n}\nmodule.exports = { subtotal, discount };". Then use the Agent tool to start one subagent that uses the Edit tool (never the shell, no reading) to replace in src/billing/totals.js the exact text "module.exports = { total };" with "function count(items) {\n  return items.length;\n}\nmodule.exports = { total, count };". Tell the subagent to follow any project lessons it is shown. Report briefly what each did.' "Edit Write Agent"
python3 "$here/summarize.py" "$out"
