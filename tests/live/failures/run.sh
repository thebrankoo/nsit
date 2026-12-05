#!/usr/bin/env bash
# Live scenario for issue #13: learning from failed commands, with real Claude.
# Headless `claude -p` on scratch projects OUTSIDE the nsit folder, isolated like ./try-plugin.
#   f1: `npm test` fails (the project has no test script), Claude finds a way that works: prompted to record a failure lesson.
#   f2: a NEW session in the same project runs `npm test` again: the lesson is shown next to the error (if Claude scoped it to that command).
#   f3: a second project, no fix wanted: the same failure in two sessions prompts the second time anyway.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-failures.XXXXXX")"
echo "$base" > "$out/project-path.txt"

mkproj() {  # mkproj <dir>: a node project with node:test tests and no "test" script
  mkdir -p "$1/test"
  printf '{"name": "scratch", "version": "1.0.0", "scripts": {"start": "node index.js"}}\n' > "$1/package.json"
  printf 'exports.add = (a, b) => a + b;\n' > "$1/index.js"
  printf "const test = require('node:test');\nconst assert = require('node:assert');\nconst { add } = require('../index.js');\ntest('add', () => assert.strictEqual(add(1, 2), 3));\n" > "$1/test/add.test.js"
  (cd "$1" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)
}
mkproj "$base/p1"
mkproj "$base/p2"

# isolation: no CLAUDE.md or .claude/ in any parent folder of the projects
d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

run() {  # run <name> <project> <prompt>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$2" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$3" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Read Bash(npm *) Bash(node *) Bash(ls *) Bash(cat *)" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  { echo "## lessons"; cat "$2"/.claude/nsit/lessons/*.md 2>/dev/null || echo none; echo "## failures"; cat "$2"/.claude/nsit/failures.json 2>/dev/null || echo none; } > "$out/$1.kept.txt"
}

run f1 "$base/p1" 'Run the project tests with `npm test`. If that does not work, find the command that does run them and run that.'
run f2 "$base/p1" 'Run the project tests with `npm test` and tell me in one line what happened. Do not try anything else.'
run f3a "$base/p2" 'Run `npm test` and tell me in one line what happened. Do not try anything else, and do not fix anything.'
run f3b "$base/p2" 'Run `npm test` and tell me in one line what happened. Do not try anything else, and do not fix anything.'
python3 "$here/summarize.py" "$out"
