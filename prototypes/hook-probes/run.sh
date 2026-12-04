#!/usr/bin/env bash
# PROTOTYPE, throwaway. Runs one probe scenario headless in a fresh scratch project.
#
#   ./run.sh <R1|R2|R3a|R3b> <out-dir>
#
# The scratch project is made in <out-dir>/project (a tiny git repo). The probe plugin
# logs every hook payload to <out-dir>/project/.probe/events.jsonl; the stream-json
# transcript goes to <out-dir>/stream.jsonl; the session transcripts are copied to
# <out-dir>/transcripts/. Run with the same isolation as ./try-plugin.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
scenario="$1"; out="$(mkdir -p "$2" && cd "$2" && pwd)"
proj="$out/project"
rm -rf "$proj"; mkdir -p "$proj/src/checkout" "$proj/src/billing" "$proj/src/other"
cat > "$proj/src/checkout/cart.js" <<'EOF'
function total(items) {
  return items.reduce((sum, i) => sum + i.price * i.qty, 0);
}

module.exports = { total };
EOF
cat > "$proj/src/billing/fees.js" <<'EOF'
function serviceFee(amount) {
  return Math.round(amount * 0.03);
}

module.exports = { serviceFee };
EOF
cat > "$proj/src/other/util.js" <<'EOF'
function noop() {}

module.exports = { noop };
EOF
printf '{\n  "name": "probe-shop",\n  "version": "1.0.0",\n  "scripts": {}\n}\n' > "$proj/package.json"
(cd "$proj" && git init -q && git add -A && git -c user.email=p@p -c user.name=probe commit -qm init)

case "$scenario" in
  R1) prompt='Make these four small changes, keep each minimal: (1) in src/checkout/cart.js add and export a function discount(total, pct) that returns the total reduced by pct percent; (2) in src/other/util.js add and export clamp(n, lo, hi); (3) in src/billing/fees.js add and export lateFee(amount) returning 5% of amount; (4) create src/payments/refund.js exporting refund(amount) that returns -amount.' ;;
  R2) prompt='Use a subagent (the Agent tool) to add and export a function fee(amount) returning 2% of amount in src/billing/fees.js. Do not edit any file yourself; delegate the edit to the subagent and then report what it did.' ;;
  R3a|R3b) prompt='btw we use pnpm in this repo, not npm, because our lockfile is pnpm-lock.yaml and npm keeps rewriting it. Anyway: add a "test" script to package.json that runs node --test.' ;;
  *) echo "unknown scenario $scenario"; exit 2 ;;
esac
nudge=0; [ "$scenario" = R3b ] && nudge=1

cd "$proj"
unset CLAUDE_CODE_PLUGIN_DIRS
PROBE_NO_NUDGE=$nudge CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
  claude -p "$prompt" --output-format stream-json --verbose \
    --setting-sources project,local --plugin-dir "$here/probe-plugin" \
    --permission-mode acceptEdits --allowedTools "Read Edit Write Glob Grep Agent Task" \
    --max-turns 30 > "$out/stream.jsonl" 2> "$out/stderr.txt" || echo "claude exited $?" >> "$out/stderr.txt"

mkdir -p "$out/transcripts"
python3 - "$proj/.probe/events.jsonl" "$out/transcripts" <<'EOF'
import json, shutil, sys
from pathlib import Path
seen = set()
for line in open(sys.argv[1]):
    r = json.loads(line)
    for k in ("transcript_path", "agent_transcript_path"):
        p = r.get(k)
        if p and p not in seen and Path(p).exists():
            seen.add(p); shutil.copy(p, Path(sys.argv[2]) / Path(p).name)
EOF
(cd "$proj" && git diff --stat && git status --short) > "$out/diff.txt" 2>&1 || true
(cd "$proj" && git diff; for f in $(git ls-files --others --exclude-standard | grep -v '^.probe/'); do echo "=== new: $f"; cat "$f"; done) >> "$out/diff.txt" 2>&1 || true
echo "done $scenario -> $out"
