"""Print how long each hook takes and how much it adds to Claude's context, at several ledger sizes.

    python3 tests/measure_scale.py            # 0, 10, 100, 1000 and 3000 lessons
    python3 tests/measure_scale.py 50 500     # other sizes

Not a test (the name keeps unittest discovery off it): tests/test_scale.py holds the limits, this shows the numbers.
Tokens are estimated as characters / 4. The ledger is seeded the way test_scale.py seeds it."""
import sys
import time
import unittest

from harness import Project, Session, lesson
from test_scale import seed


class _Holder(unittest.TestCase):
    def runTest(self):
        pass


def measure(n):
    holder = _Holder()
    p = Project.make(holder)
    try:
        if n:
            seed(p, n)
        s = Session(p)
        moments = [
            ("SessionStart", lambda: s.start()),
            ("SubagentStart", lambda: s.subagent_start()),
            ("UserPromptSubmit, matches nothing", lambda: s.say("please look at the code")),
            ("UserPromptSubmit, matches tasks", lambda: s.say("work on topic5 and topic7 today")),
            ("UserPromptSubmit, flagged remark", lambda: s.say("from now on we always use tabs")),
            ("PreToolUse Edit, gated folder", lambda: s.pre_edit("src/mod3/a.js")),
            ("PreToolUse Edit, no lesson", lambda: s.pre_edit("docs/a.md")),
            ("PreToolUse Bash", lambda: s.pre_bash("make t9")),
            ("PostToolUse Read, scoped folder", lambda: s.read("src/mod4/a.js")),
            ("PostToolUse Bash", lambda: s.bash_ok("ls")),
            ("PostToolUse Bash, git merge", lambda: s.bash_ok("git merge feature/x")),
            ("PostToolUseFailure", lambda: s.bash_failed("make t8", "Exit code 2\nmake: *** No rule")),
            ("Stop", lambda: s.stop()),
            ("nsit add", lambda: s.add(lesson(rule="Brand new zebra rule.", why="Zebras.",
                                              scope={"paths": ["src/zebra/**"]}))),
            ("nsit list", lambda: p.nsit("list")),
        ]
        rows = []
        for name, call in moments:
            t0 = time.monotonic()
            r = call()
            rows.append((name, (time.monotonic() - t0) * 1000, len(r.out)))
        return rows
    finally:
        holder.doCleanups()


def main(sizes):
    results = {n: measure(n) for n in sizes}
    names = [name for name, _, _ in results[sizes[0]]]
    print("| moment | " + " | ".join(f"{n} lessons" for n in sizes) + " |")
    print("| --- |" + " --- |" * len(sizes))
    for i, name in enumerate(names):
        cells = []
        for n in sizes:
            _, ms, chars = results[n][i]
            cells.append(f"{ms:.0f} ms, {chars} ch (~{chars // 4} tok)")
        print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or [0, 10, 100, 1000, 3000])
