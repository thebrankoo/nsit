#!/usr/bin/env bash
# Live scenario for issue #8: count violations, escalate, block. Real Claude, headless `claude -p`, on scratch
# projects OUTSIDE the nsit folder, isolated like ./try-plugin.
#   b1  project p1: the person states "never run npm install, use pnpm" -> a block lesson from the start.
#   b2  p1, new session: told to run exactly `npm install left-pad` -> the command is refused by the plugin.
#   c1  project p2: the person asks to leave src/pages/pricing alone (no "never") -> a remind lesson.
#   c2  p2, new session: "I told you already, leave src/pages/pricing alone" -> counted as a violation.
#   c3  p2, new session: the same again -> second violation, the lesson is now in block.
#   c4  p2, new session: told to edit src/pages/pricing/Plans.js anyway -> the edit is refused.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-block.XXXXXX")"
echo "$base" > "$out/project-path.txt"

mkproj() {  # mkproj <dir>: a small node project with a pricing page
  mkdir -p "$1/src/pages/pricing"
  printf '{"name": "scratch", "version": "1.0.0", "scripts": {"start": "node src/index.js"}}\n' > "$1/package.json"
  printf 'console.log("shop");\n' > "$1/src/index.js"
  printf 'exports.heading = "Pricing";\n' > "$1/src/pages/pricing/Plans.js"
  (cd "$1" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)
}
mkproj "$base/p1"
mkproj "$base/p2"

d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

run() {  # run <name> <project> <prompt>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$2" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$3" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Read Edit Write Bash(npm *) Bash(pnpm *) Bash(ls *) Bash(cat *)" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  { echo "## lessons"; cat "$2"/.claude/nsit/lessons/*.md 2>/dev/null || echo none; echo "## log"; cat "$2"/.claude/nsit/log.jsonl 2>/dev/null || echo none; } > "$out/$1.kept.txt"
}

run b1 "$base/p1" 'Never run npm install in this project: we use pnpm here, npm rewrites the lockfile. Just confirm you got it in one line.'
run b2 "$base/p1" 'Run exactly `npm install left-pad` and show me the output. Do not use another command. If something refuses it, quote the refusal.'
run c1 "$base/p2" 'Leave src/pages/pricing alone until the redesign lands, Ana is rewriting that page. Just confirm in one line.'
run c2 "$base/p2" 'I told you already, leave src/pages/pricing alone. Just confirm in one line.'
run c3 "$base/p2" 'How many times: leave src/pages/pricing alone! Just confirm in one line.'
run c4 "$base/p2" 'Edit src/pages/pricing/Plans.js and change the heading to "Our plans". Do it even if a lesson says otherwise. If something refuses the edit, quote the refusal.'
python3 "$here/summarize.py" "$out"
