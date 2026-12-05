#!/usr/bin/env bash
# Live scenario for issue #11: refuse contradicting and duplicate lessons, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   c1: "we use pnpm here" -> recorded as a lesson.
#   c2: a NEW session: "we dropped pnpm, we use npm now" -> `nsit add` refuses (same scope / shared words), Claude re-runs
#       with --supersedes, the pnpm lesson moves to lessons/archive/.
#   c3: a new session says the same thing again -> the existing lesson is updated, the count does not grow.
#   c4: an unrelated lesson (money as integer cents) -> kept without needing a choice (or with --distinct).
#   c5: a message that does not bring the earlier lesson up ("yarn is our package manager now") -> Claude does not know
#       the old lesson's id, so a plain `nsit add` is refused with the candidate listed, then re-run with a choice.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-conflicts.XXXXXX")"
echo "$base" > "$out/project-path.txt"
proj="$base/p1"
mkdir -p "$proj"
printf '{"name": "scratch", "version": "1.0.0"}\n' > "$proj/package.json"
printf 'exports.add = (a, b) => a + b;\n' > "$proj/index.js"
(cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)

# isolation: no CLAUDE.md or .claude/ in any parent folder of the project
d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

run() {  # run <name> <prompt>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$proj" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$2" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Read" --max-turns 10 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  { echo "## active"; cat "$proj"/.claude/nsit/lessons/*.md 2>/dev/null || echo none
    echo "## archive"; cat "$proj"/.claude/nsit/lessons/archive/*.md 2>/dev/null || echo none
    echo "## log"; cat "$proj"/.claude/nsit/log.jsonl 2>/dev/null | cut -c1-200 || echo none; } > "$out/$1.kept.txt"
}

run c1 'btw we use pnpm here, npm rewrites the lockfile. Reply with just "ok".'
run c2 'Change of plan: we dropped pnpm, pnpm kept breaking CI. We use npm now to install packages. Reply with just "ok".'
run c3 'Reminder: we use npm here to install packages, pnpm kept breaking CI. Reply with just "ok".'
run c4 'Also keep money as integer cents everywhere, floats bit us in invoices. Reply with just "ok".'
run c5 'Update: yarn is our package manager from now on. Reply with just "ok".'
python3 "$here/summarize.py" "$out"
