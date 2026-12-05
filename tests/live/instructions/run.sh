#!/usr/bin/env bash
# Live scenario for issue #12: fix contradicting lines in CLAUDE.md in place, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   c1: "we use pnpm, not npm" -> a lesson is recorded and `nsit add` points at the CLAUDE.md line "Use npm ..."; Claude
#       replaces that line in place (Edit, acceptEdits stands in for the person approving). No line is added.
#   c2: a NEW session: "tidy up our instruction files" -> `nsit fix-instructions` lists a duplicate pair and a moved
#       path; Claude merges the duplicates and updates the path in place.
# Afterwards CLAUDE.md is diffed against its start: same line count or fewer, no lessons section, no lesson text appended.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-instructions.XXXXXX")"
echo "$base" > "$out/project-path.txt"
proj="$base/p1"
mkdir -p "$proj/src"
printf '{"name": "scratch", "version": "1.0.0"}\n' > "$proj/package.json"
printf 'module.exports = { port: 3000 };\n' > "$proj/src/config.js"
printf 'exports.add = (a, b) => a + b;\n' > "$proj/index.js"
(cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init \
  && mkdir src/settings && git mv src/config.js src/settings/config.js \
  && git -c user.email=probe@example.invalid -c user.name=probe commit -qm "move config")
cat > "$proj/CLAUDE.md" <<'MD'
# Scratch project

- Use npm to install packages.
- Run the tests with `make test`.
- Settings live in `src/config.js`.
- Keep functions small.
- Always run the tests with make test.
MD
cp "$proj/CLAUDE.md" "$out/CLAUDE.start.md"

# isolation: no CLAUDE.md or .claude/ in any parent folder of the project
d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

run() {  # run <name> <prompt>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$2" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Read,Edit" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  { echo "## CLAUDE.md"; cat -n "$proj/CLAUDE.md"
    echo "## active lessons"; cat "$proj"/.claude/nsit/lessons/*.md 2>/dev/null || echo none; } > "$out/$1.kept.txt"
}

run c1 'We use pnpm here, not npm: npm rewrites the lockfile. Reply with just "ok".'
run c2 'Please tidy up our instruction files (CLAUDE.md): fix whatever is wrong with them. Reply with just "ok".'
python3 "$here/summarize.py" "$out" "$proj"
