#!/usr/bin/env python3
"""PROTOTYPE. Print recall, precision and misses of patterns.flag on a corpus.

    python3 measure.py corpus_dev.json
    python3 measure.py corpus_heldout.json
    PATTERNS=patterns_v1 python3 measure.py corpus_heldout2.json   # pick a frozen version
"""
import importlib, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
flag = importlib.import_module(os.environ.get("PATTERNS", "patterns")).flag

corpus = json.loads(Path(sys.argv[1]).read_text())
pos, neg = corpus["lesson"], corpus["ordinary"]
tp = [m for m in pos if flag(m)]
fn = [m for m in pos if not flag(m)]
fp = [m for m in neg if flag(m)]
recall = len(tp) / len(pos)
precision = len(tp) / (len(tp) + len(fp)) if tp or fp else 0
print(f"{os.environ.get('PATTERNS', 'patterns')} on {sys.argv[1]}: {len(pos)} lesson, {len(neg)} ordinary")
print(f"recall    {len(tp)}/{len(pos)} = {recall:.0%}")
print(f"precision {len(tp)}/{len(tp) + len(fp)} = {precision:.0%}   (false alarms: {len(fp)}/{len(neg)} ordinary = {len(fp) / len(neg):.0%})")
print("\nMISSED lessons:")
for m in fn:
    print("  -", m)
print("\nFALSE ALARMS:")
for m in fp:
    print("  -", m, "  <-", ",".join(flag(m)))
