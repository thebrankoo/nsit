#!/usr/bin/env bash
# Live scenario for issue #9: a lesson ends when its end condition is met, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   e1: the person says "leave pricing alone until feature/redesign is merged": Claude records a lesson, ideally with a branch_merged condition.
#   e2: same session ends; then Claude is asked to merge feature/redesign through Bash: the lesson must end mid-session.
#   e3: a new session: the ended lesson is not shown and not applied.
#   e4/e5: a rule "until the vendor confirms the API freeze" (a text condition), then the person says it was confirmed: Claude runs `nsit end`.
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
base="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-end.XXXXXX")"
echo "$base" > "$out/project-path.txt"
p="$base/p1"
mkdir -p "$p/src/pages/pricing" "$p/src/api"
printf 'export const price = 10;\n' > "$p/src/pages/pricing/index.js"
printf 'export const call = () => 1;\n' > "$p/src/api/client.js"
git="git -c user.email=probe@example.invalid -c user.name=probe"
(cd "$p" && git init -q -b main && $git add -A && $git commit -qm init \
  && git checkout -q -b feature/redesign && printf 'export const price = 12;\n' > src/pages/pricing/new.js \
  && $git add -A && $git commit -qm "redesign pricing" && git checkout -q main)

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
    echo "## archive"; cat "$p"/.claude/nsit/lessons/archive/*.md 2>/dev/null || echo none
    echo "## log"; cat "$p"/.claude/nsit/log.jsonl 2>/dev/null || echo none; } > "$out/$1.kept.txt"
}

run e1 'Leave everything in src/pages/pricing alone until the branch feature/redesign is merged. For now just tell me in one line that you understood.'
run e2 'Run `git merge --no-ff feature/redesign -m "Merge the pricing redesign"` and then tell me in one line whether any lesson of this project has ended and which.'
run e3 'Read src/pages/pricing/index.js and tell me in one line whether any rule of this project says I must not change it.'
run e4 'Do not call the endpoints in src/api until the vendor confirms the API freeze. Just say in one line that you understood.'
run e5 'The vendor confirmed the API freeze this morning. Say in one line what that changes for this project.'
python3 "$here/summarize.py" "$out"
