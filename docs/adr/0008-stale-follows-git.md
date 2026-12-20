# Follow git for moved paths, judge only paths git has seen

A lesson names paths in `anchors` and in `scope.paths` (the folder a glob starts in). When one is missing, the plugin asks git what became of it, only then:

- **Moved**: git shows a rename. It sees a committed one, a staged `git mv`, and a plain `mv` of a tracked file (the working tree is added to a throwaway copy of the index with its own object folder, so the repository is untouched). Renames of a folder are read from the renames of the files in it. The lesson's anchors, path scope and the old path in its `rule` and `why` are rewritten, and each repair is a `repair` line in `log.jsonl`. The person's words in `source` are never rewritten.
- **Gone**: git knows the path (it is in the history of the checked-out branch) and shows no rename. The lesson becomes `stale`: it stays in `lessons/`, is not applied (every injection, gate and block already looks at `status: active` only), and is named at every session start until it is ended (`nsit end`) or its paths are back, when it turns active again by itself. One missing path makes the lesson stale, since it no longer describes the code.
- **Unknown**: git never saw the path, or the project is not a git repository. Nothing is done: a lesson may name files still to be created, and a wrongly stale lesson would silently stop applying.

_Update (#19): a path glob with no slash and no leading `/` (`fees.js`, `migrations`, `*.sql`) matches by name in any folder, so it names no one path and is never judged stale or repaired. `/fees.js` names the root file and is: a repair keeps the `/` (`/lib/fees.js`)._

_Update (#76): a Bash command is also judged before it runs when it runs a script whose path is missing. The script is the first word with a `/` (or the file after an interpreter such as `bash`, `source` or `python3`), up to a `cd`. Only a rename refuses the command, every time it runs, and names the new path; a script that is gone with no rename, or that git never saw, is left to the command's own error. The check costs no git call unless the script path is missing._

The scan runs at session start and after `mv`, `git mv`, `git merge`, `pull`, `checkout` and `switch`. When nothing is missing it costs no git call.

The same scan reads paths in `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` and `.claude/rules/*.md` (backticked, or plain words with a slash) and reports `file:line`, the path and its new location. ADR 0002 lets the plugin fix a moved path in an instruction, but the person's file is theirs: the report tells Claude to fix the line with the person's go-ahead. The report never copies the line, which may hold anything. Each line is reported once per session.

## Considered Options

- **Mark a lesson stale only when all its paths are gone**: rejected. A rule that names a deleted file describes code that is not there; the person is told which path and can restore it.
- **Rewrite `CLAUDE.md` ourselves**: rejected for now, see above; the instruction stays the person's.
- **`git add -N` or `git mv --dry-run` to see an unstaged `mv`**: rejected. The first changes the index, the second says nothing about moves already made.
- **Judge a missing path stale even if git never saw it**: rejected, see Unknown.
