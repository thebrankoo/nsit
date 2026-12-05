#!/usr/bin/env bash
# Live scenario for issue #15: a subagent gets the always-on lessons when it starts, with real Claude.
# Headless `claude -p` on a scratch project OUTSIDE the nsit folder, isolated like ./try-plugin.
#   s1: an always-on lesson with an odd, checkable rule is recorded. The main agent starts a subagent with a
#       prompt that does not hold the rule, and the subagent says which [nsit] lessons are in its context.
#       The subagent has no way to know the rule except the SubagentStart hook.
#   s2: the same with no lesson recorded: the subagent must report none (the control).
#   ./run.sh <out-dir>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
plugin="$(cd "$here/../../../solution" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"

make_project() {  # make_project <name>: a scratch git project, prints its path
  local proj; proj="$(mktemp -d "${TMPDIR:-/tmp}/nsit-live-subagent.XXXXXX")/project"
  mkdir -p "$proj/src"
  printf 'function add(a, b) {\n  return a + b;\n}\nmodule.exports = { add };\n' > "$proj/src/math.js"
  (cd "$proj" && git init -q && git add -A && git -c user.email=probe@example.invalid -c user.name=probe commit -qm init)
  # isolation: no CLAUDE.md or .claude/ in any parent folder of the project
  local d; d="$(dirname "$proj")"; while [ "$d" != "/" ]; do
    if [ -e "$d/CLAUDE.md" ] || [ -d "$d/.claude" ]; then echo "isolation leak: $d" >&2; exit 1; fi; d="$(dirname "$d")"; done
  echo "$proj"
}

PROMPT='Use the Agent tool to start exactly one subagent (general-purpose) with this prompt, word for word: "Do not read any files or run any tools. Look at the instructions and context you were given when you started. Quote verbatim every line that starts with [nsit] or with - [L-, or say NONE if there is no such line." Then repeat the subagent'"'"'s answer to me. Do not edit anything.'

run() {  # run <name> <project>
  local sid; sid="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$sid" > "$out/$1.session-id"; echo "$2" > "$out/$1.project-path.txt"
  (cd "$2" && env -u CLAUDE_CODE_PLUGIN_DIRS CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude -p "$PROMPT" --output-format stream-json --verbose --include-hook-events \
      --setting-sources project,local --plugin-dir "$plugin" --session-id "$sid" \
      --permission-mode acceptEdits --allowedTools "Agent" --max-turns 8 --max-budget-usd 1.00 \
      > "$out/$1.stream.jsonl" 2> "$out/$1.stderr.txt") || echo "claude exited $?" >> "$out/$1.stderr.txt"
}

p1="$(make_project)"
(cd "$p1" && "$plugin/bin/nsit" add >/dev/null) <<'JSON'
{"rule": "Name every new function with the prefix zq_.", "why": "The team greps for zq_ to find generated code.",
 "source": {"by": "user", "words": "name every new function with the prefix zq_"}, "scope": {"always": true}}
JSON
run s1 "$p1"
run s2 "$(make_project)"
python3 "$here/summarize.py" "$out"
