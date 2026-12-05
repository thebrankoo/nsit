---
name: fix-instructions
description: Fix the instruction files (`CLAUDE.md`, `.claude/rules/`) with `nsit fix-instructions`. Use when the person asks to tidy, clean up, audit or fix CLAUDE.md or the project's instructions, when a line there contradicts what they just told you, or after `nsit add` points at an instruction line that may contradict a new lesson.
---

# Fix the instruction files

Lessons live only in `.claude/nsit/`. **Never add a lesson to `CLAUDE.md` or `.claude/rules/`**, and never start a lessons section there. The plugin touches those files only to fix a line in place: replace a line a lesson contradicts, update a path that moved, merge duplicates.

Run exactly this (nothing else in the same command), so it runs without a permission prompt:

```bash
nsit fix-instructions
```

It changes nothing. It lists, with file and line number:

- **lines a lesson may contradict (or repeat)**, with the lesson. If the lesson is the newer word, replace that one line with the lesson's rule (same place, still one line). If the line is about something else, leave it;
- **lines naming a path that is gone**, with where it moved when git or a file of the same name shows it. Update the path in that line, or delete the line if it is obsolete;
- **lines that say the same thing**. Keep one (merge any extra detail into it) and delete the other.

Make each fix with the Edit tool, so the person approves the edit. Don't rewrite whole files, reorder, reword lines that are fine, or add anything the report did not list. Run `nsit fix-instructions` again afterwards: it should say the files look clean.

After `nsit add`, the answer may end with "This instruction line may contradict the new lesson" and a file:line. Do the same for that one line: replace it in place if the lesson is the newer word, otherwise leave it.
