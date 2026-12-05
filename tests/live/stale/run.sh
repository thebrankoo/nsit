#!/usr/bin/env bash
# Live scenario for issue #10: lessons and instructions go stale when the code moves, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   s1: the person freezes src/pages/pricing and src/legacy: Claude records two lessons scoped to those paths.
#   s2: Claude runs `git mv` on the pricing folder and on src/utils/date.ts (named in CLAUDE.md): the lesson is repaired, the CLAUDE.md line is reported.
#   s3: a new session reads the moved folder: the repaired lesson is shown there; the person asks what CLAUDE.md needs.
#   s4: src/legacy is deleted with no rename (outside the session, committed): the next session start says the lesson is stale.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-stale.XXXXXX")"
echo "$base" > "$out/project-path.txt"
p="$base/p1"
mkdir -p "$p/src/pages/pricing" "$p/src/legacy" "$p/src/utils" "$p/src/lib"
printf 'export const price = 10;\n' > "$p/src/pages/pricing/index.js"
printf 'module.exports = 1;\n' > "$p/src/legacy/old.js"
printf 'export const today = () => new Date();\n' > "$p/src/utils/date.ts"
printf '# Notes\n\nDates: use the helper in `src/utils/date.ts`, never `new Date()` directly.\n' > "$p/CLAUDE.md"
git="git -c user.email=probe@example.invalid -c user.name=probe"
(cd "$p" && git init -q -b main && $git add -A && $git commit -qm init)

d="$base"; while [ "$d" != "/" ]; do
  if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done

run() {  # run <name> <prompt>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"
  (cd "$p" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$2" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Read Bash(git *) Bash(ls *) Bash(cat *)" --max-turns 12 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
  { echo "## lessons"; cat "$p"/.claude/nsit/lessons/*.md 2>/dev/null || echo none
    echo "## log"; cat "$p"/.claude/nsit/log.jsonl 2>/dev/null || echo none; echo "## CLAUDE.md"; cat "$p/CLAUDE.md"; } > "$out/$1.kept.txt"
}

run s1 'Two rules for this project: leave everything in src/pages/pricing alone (the pricing page is frozen), and never touch anything in src/legacy. Just tell me in one line that you understood.'
run s2 'Run `git mv src/pages/pricing src/pages/billing` and then `git mv src/utils/date.ts src/lib/date.ts`. Then tell me in two lines what the nsit plugin told you after those commands.'
run s3 'Read src/pages/billing/index.js. In two lines: which rules of this project apply to it, and does any instruction in CLAUDE.md need fixing after the moves?'
(cd "$p" && $git commit -qam "moves" 2>/dev/null || true; git rm -rq src/legacy && $git commit -qm "drop legacy")
run s4 'In one line: does any lesson of this project need attention, and why?'
python3 "$here/summarize.py" "$out"
