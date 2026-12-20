"""Staleness: lessons and instructions that name a path that is not there any more.

A lesson names paths in `anchors` and in `scope.paths` (the folder a glob starts in). When one is missing the plugin
asks git, in this order, what happened to it:

    moved    git shows a rename (committed, staged, or a plain `mv` that git sees as one): the lesson's anchors and
             scope are rewritten to the new path and the change is logged ("repair")
    gone     git knows the path (it was in the history) and shows no rename: the lesson becomes `stale`, is not
             applied, and is shown at session start until it is ended or its paths are back ("stale", "revive")
    unknown  git never saw the path (a file still to be created), or the project is not a git repository: left alone

The same scan reads the paths named in `CLAUDE.md` and `.claude/rules/` and reports the lines whose path moved (with
the new location) or is gone. Those files are only reported on, never edited, and the report never copies a line.

It runs at session start and after a Bash command that moves files (`mv`, `git mv`) or the work (`git merge`, `pull`,
`checkout`, `switch`). Before a Bash command runs a script that moved, the same rename lookup is used (`moved_scripts`).
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from . import redact
from . import scope as scopes
from .lesson import is_inside
from .store import _write_atomic, now

MOVES = re.compile(r"(?:mv|git\s+(?:-{1,2}[\w-]+(?:=\S+)?\s+(?:[^\s-]\S*\s+)?)*mv)\b")
RENAMES_LOOKED_AT = 3000      # commits of history searched for renames
MAX_CHAIN = 10                # renames followed one after the other
MAX_PATHS = 200               # paths looked at in one scan
INSTRUCTION_FILES = ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
RULES_DIR = ".claude/rules"
REPORTED = "stale-reported.json"  # in the session's folder: the instruction lines already reported this session

_BACKTICKED = re.compile(r"`([^`\n]+)`")
_PLAIN = re.compile(r"(?<![\w./@:~$-])(?:\./)?[\w.-]+(?:/[\w.-]+)+/?(?![\w@])")
_FILE_NAME = re.compile(r"[\w.-]+\.[A-Za-z][\w]{0,7}")


def moves_paths(command):
    """True if a part of the Bash command is `mv` or `git mv`."""
    return any(MOVES.match(scopes.without_prefix(part)) for part in scopes.command_parts(command or ""))


# --- git ------------------------------------------------------------------------------------------------

def _git(root, *args, env=None):
    """Output of a git command in the project, or None if it fails."""
    try:
        done = subprocess.run(["git", "-c", "core.quotePath=false", "-C", str(root), *args], capture_output=True,
                              text=True, timeout=5, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", **(env or {})})
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _renames(root):
    """(old, new) pairs of renames git shows, the newest first: those not committed yet (staged, or a plain `mv`),
    then the history of the checked-out branch. The working tree is looked at through a temporary copy of the index
    with its own object folder, so nothing in the repository changes."""
    pairs = []
    git_path = lambda what: (_git(root, "rev-parse", "--git-path", what) or "").strip()  # noqa: E731
    index, objects = git_path("index"), git_path("objects")
    if index and objects and _git(root, "rev-parse", "--verify", "--quiet", "HEAD") is not None:
        index, objects = (Path(root) / p for p in (index, objects))
        tmp = tempfile.mkdtemp(prefix="nsit-index-")
        try:
            if index.exists():
                shutil.copyfile(index, Path(tmp) / "index")
            env = {"GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_OBJECT_DIRECTORY": str(Path(tmp) / "objects"),
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(objects)}
            (Path(tmp) / "objects").mkdir()
            if _git(root, "add", "-A", env=env) is not None:
                pairs += _parse(_git(root, "diff", "--cached", "-M", "--name-status", "HEAD", env=env))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    pairs += _parse(_git(root, "log", "-M", "--diff-filter=R", "--name-status", "--format=",
                         "-n", str(RENAMES_LOOKED_AT)))
    return pairs


def _parse(out):
    pairs = []
    for line in (out or "").splitlines():
        cols = line.split("\t")
        if len(cols) == 3 and cols[0].startswith("R") and not any(c.startswith('"') for c in cols[1:]):
            pairs.append((cols[1], cols[2]))
    return pairs


def _known(root, path):
    """True if the path is in the history of the checked-out branch: it was there once."""
    out = _git(root, "log", "-n", "1", "--format=%h", "--", path)
    return bool(out and out.strip())


def _rewrite(path, old, new):
    """`path` with its start `old` replaced by `new`, or None if it is not under `old`."""
    if path == old:
        return new
    return new + path[len(old):] if path.startswith(old + "/") else None


def _moved_to(root, renames, path):
    """Where `path` is now, following the renames git shows one after the other (the folder `a` moved to `b`, then
    `b/x` to `c/x`), or None if no rename leads to a path that exists."""
    current, limit = path, len(renames)
    for _ in range(MAX_CHAIN):
        votes, newest = Counter(), {}
        for i, (old, new) in enumerate(renames[:limit]):
            rest = old[len(current):] if (old == current or old.startswith(current + "/")) else None
            if rest is None or (rest and not new.endswith(rest)):
                continue
            target = new[:len(new) - len(rest)]
            if target and target != current:  # a file renamed inside the folder says nothing about the folder
                votes[target] += 1
                newest[target] = min(i, newest.get(target, i))
        if not votes:
            return None
        target = max(votes, key=lambda t: (votes[t], -newest[t]))
        if os.path.lexists(os.path.join(root, target)):
            return target
        current, limit = target, newest[target]
    return None


class Judge:
    """What became of the paths named in lessons and instructions. Git is asked only about a path that is missing."""

    def __init__(self, root):
        self.root = Path(root)
        self._renames = None
        self._seen = {}

    def verdict(self, path):
        """("there", None), ("moved", new path), ("gone", None) or ("unknown", None)."""
        if path in self._seen:
            return self._seen[path]
        if os.path.lexists(self.root / path):
            out = ("there", None)
        elif not _known(self.root, path):
            out = ("unknown", None)
        else:
            if self._renames is None:
                self._renames = _renames(self.root)
            new = _moved_to(self.root, self._renames, path)
            out = ("moved", new) if new else ("gone", None)
        self._seen[path] = out
        return out


def is_path(text):
    """True if `text` looks like a path inside the project (not a URL, a flag, a glob of everything or a command)."""
    return bool(text) and len(text) <= 200 and is_inside(text) and not re.search(r"[\s<>|;&$()=]|://", text) \
        and not text.startswith("-") and ("/" in text or bool(_FILE_NAME.fullmatch(text)))


# --- Bash commands that run a script that moved -----------------------------------------------------------

CHANGES_FOLDER = ("cd", "pushd")                  # the cwd is unknown after these: the command is not read further
INTERPRETERS = re.compile(r"bash|sh|zsh|dash|ksh|source|\.|python(?:\d+(?:\.\d+)*)?|node|ruby|perl|php")
NO_SCRIPT_FLAGS = ("-c", "-m", "-e", "--eval", "-")  # `bash -c ...`, `python3 -m pytest`: no script file runs
EXPANDED = re.compile(r"[$`*?\[{~]")              # a word that is expanded or globbed is not one path
MAX_CANDIDATES = 10                               # script words looked at in one command


def _script_word(words):
    """The word of a command part that names the script it runs, or None. The first word if it has a `/`
    (`scripts/seed_db.sh`, `./scripts/seed_db.sh`); a bare first word is looked up on PATH, so it is not one. After
    an interpreter (`bash seed.sh`, `python3 -m x`), the first word that is not a flag; a flag like `-c` first means
    no script file runs."""
    if not words:
        return None
    first = words[0]
    if "/" in first:
        return first
    if INTERPRETERS.fullmatch(first):
        for word in words[1:]:
            if word in NO_SCRIPT_FLAGS:
                return None
            if not word.startswith("-"):
                return word
    return None


def moved_scripts(root, cwd, command, judge=None):
    """[(old, new)] project-relative paths: the scripts the Bash command runs that are missing and that git shows
    were renamed, with where they are now. [] when none.

    Rules, kept simple and conservative: the command is cut to MAX_COMMAND characters and split into parts (see
    `scope.command_parts`). A part that changes folder (`cd`, `pushd`) ends the reading: the cwd is unknown after it.
    The words of a part are read after `scope.without_prefix` (shlex, or a plain split when the quotes do not
    balance). The script word is picked by `_script_word`. A word with shell expansion or glob characters, one that
    is not a path inside the project, or one that is the project folder itself is skipped. At most MAX_CANDIDATES
    words are looked at. Each path goes to `judge` (`Judge(root)` by default), so a path that exists makes no git
    call, and only a path git shows renamed is kept."""
    if not isinstance(command, str):
        return []
    judge = judge or Judge(root)
    found, looked = [], []
    for part in scopes.command_parts(command[:scopes.MAX_COMMAND]):
        text = scopes.without_prefix(part)
        try:
            words = shlex.split(text)
        except ValueError:
            words = text.split()
        if words and words[0] in CHANGES_FOLDER:
            break
        word = _script_word(words)
        if not word or EXPANDED.search(word):
            continue
        rel = scopes._relative(word, cwd, root)
        if not rel or not is_path(rel) or rel in looked:
            continue
        if len(looked) == MAX_CANDIDATES:
            break
        looked.append(rel)
        what, new = judge.verdict(rel)
        if what == "moved" and (rel, new) not in found:
            found.append((rel, new))
    return found


# --- lessons ----------------------------------------------------------------------------------------------

def named_paths(fm):
    """The paths a lesson names: its anchors and the folder each of its path globs starts in. A glob that
    matches by name in any folder (`fees.js`, `*.sql`) names no one path, so it is left out."""
    out = []
    for anchor in fm.get("anchors") or []:
        if isinstance(anchor, str):
            out.append(scopes.clean(anchor).rstrip("/"))
    for glob in (fm.get("scope") or {}).get("paths") or []:
        if isinstance(glob, str) and not scopes.any_folder(glob):
            out.append(scopes.literal_dir(glob).rstrip("/"))
    return [p for p in dict.fromkeys(out) if p and is_inside(p) and not re.search(r"[\s<>|;&$()=]|://", p)][:MAX_PATHS]


def _repointed(fm, moves):
    """The lesson with its anchors and path globs moved to `moves` ({old: new}). A glob that matches in any
    folder is not moved; one tied to the root keeps its leading / (`/fees.js` -> `/lib/fees.js`), and one that
    did not move is kept as written."""
    def move(path, base):
        for old, new in moves.items():
            if base and (base == old or base.startswith(old + "/")):
                return _rewrite(base, old, new) + path[len(base):]
        return path

    def move_glob(glob):
        if not isinstance(glob, str) or scopes.any_folder(glob):
            return glob
        body = scopes.clean(glob)
        moved = move(body, scopes.literal_dir(glob).rstrip("/"))
        return glob if moved == body else ("/" if scopes.is_rooted(glob) else "") + moved

    out = dict(fm)
    for key in ("rule", "why"):  # the sentence names the path too, and Claude is shown it
        if isinstance(fm.get(key), str):
            out[key] = _reworded(fm[key], moves)
    out["anchors"] = [move(scopes.clean(a), scopes.clean(a).rstrip("/")) if isinstance(a, str) else a
                      for a in fm.get("anchors") or []]
    paths = (fm.get("scope") or {}).get("paths")
    if paths:
        out["scope"] = {**fm["scope"], "paths": [move_glob(g) for g in paths]}
    return out


def _reworded(text, moves):
    """`text` with each moved path it names (whole, not part of a longer name) replaced by its new location."""
    for old in sorted(moves, key=len, reverse=True):
        text = re.sub(rf"(?<![\w./-]){re.escape(old)}(?![\w-]|\.\w)", lambda _, new=moves[old]: new, text)
    return text


def _distinct(moves):
    """The moves without those a move of a folder around them already says (the file `a/x` moving with `a`)."""
    return {old: new for old, new in moves.items()
            if not any(other != old and _rewrite(old, other, moves[other]) == new for other in moves)}


def scan(store, judge=None):
    """Look at every active or stale lesson. Returns (repaired, newly_stale, revived): lists of
    (lesson as now kept, [(old, new)] / [gone paths] / None). Lessons are changed under the lessons lock."""
    judge = judge or Judge(store.root)
    repaired, newly_stale, revived = [], [], []
    if not any(fm.get("status") in ("active", "stale") and named_paths(fm) for _, fm in store.lessons()):
        return repaired, newly_stale, revived  # nothing names a path: no lock, nothing written
    with store.locked():
        for path, fm in store.lessons():
            if fm.get("status") not in ("active", "stale"):
                continue
            moves, gone = {}, []
            for p in named_paths(fm):
                what, new = judge.verdict(p)
                if what == "moved":
                    moves[p] = new
                elif what == "gone":
                    gone.append(p)
            new_fm = _repointed(fm, moves) if moves else dict(fm)
            if gone:
                prior = fm.get("stale") if fm.get("status") == "stale" else None
                new_fm["status"] = "stale"
                new_fm["stale"] = prior if isinstance(prior, dict) and prior.get("paths") == gone \
                    else {"paths": gone, "time": now()}
            elif fm.get("status") == "stale":
                new_fm["status"] = "active"
                new_fm.pop("stale", None)
            if new_fm == fm:
                continue
            try:
                _, kept = store.write_lesson(new_fm, path)
            except redact.SecretRefused:
                continue  # session start reports the lesson that can't be made safe
            except OSError as e:
                store.log_skipped_write(fm.get("id"), "repair", e)  # left as it was: the other lessons go on
                continue
            moves = _distinct(moves)
            for old, new in moves.items():
                store.append_log({"action": "repair", "id": fm["id"], "from": old, "to": new})
            if moves:
                repaired.append((kept, sorted(moves.items())))
            if gone and fm.get("status") != "stale":
                store.append_log({"action": "stale", "id": fm["id"], "paths": gone})
                newly_stale.append((kept, gone))
            elif not gone and fm.get("status") == "stale":
                store.append_log({"action": "revive", "id": fm["id"]})
                revived.append((kept, None))
    return repaired, newly_stale, revived


def stale_lessons(store):
    """The lessons now stale, as kept."""
    return [fm for _, fm in store.lessons() if fm.get("status") == "stale"]


# --- CLAUDE.md and .claude/rules/ -------------------------------------------------------------------------

def _instruction_files(root):
    files = [f for f in INSTRUCTION_FILES if (root / f).is_file()]
    rules = root / RULES_DIR
    if rules.is_dir():
        files += sorted(str(p.relative_to(root)).replace(os.sep, "/") for p in rules.rglob("*.md") if p.is_file())
    return files


def _paths_in(line):
    """The paths a line of an instruction file names: those in backticks, and any path-like word."""
    found = []
    for span in _BACKTICKED.findall(line):
        word = span.strip().lstrip("@")
        word = re.sub(r":\d+(?::\d+)?$", "", word)
        found.append(scopes.literal_dir(word) if scopes.is_glob(word) else word)
    for word in _PLAIN.findall(_BACKTICKED.sub(" ", line)):
        found.append(word)
    out = []
    for word in found:
        word = scopes.clean(word.rstrip(".,;:)")).rstrip("/")
        if is_path(word) and word not in out:
            out.append(word)
    return out


def instruction_findings(store, judge=None):
    """[(file, line number, path, new location or None)] for the lines of CLAUDE.md and .claude/rules/ that name
    a path that moved or is gone. A path git never saw is not reported."""
    judge = judge or Judge(store.root)
    found, looked = [], 0
    for rel in _instruction_files(store.root):
        try:
            text = (store.root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for path in _paths_in(line):
                looked += 1
                if looked > MAX_PATHS * 5:
                    return found
                what, new = judge.verdict(path)
                if what in ("moved", "gone"):
                    found.append((rel, number, path, new))
    return found


def unreported(store, findings):
    """The findings not yet reported this session (its folder is cleared at session start), which now count as reported."""
    f = store.session_dir / REPORTED
    try:
        done = set(json.loads(f.read_text()))
    except (OSError, ValueError, TypeError):
        done = set()
    keyed = {f"{rel}:{number}:{path}": item for item in findings for rel, number, path, _ in [item]}
    fresh = [item for key, item in keyed.items() if key not in done]
    if fresh:
        store.ensure_session()
        _write_atomic(f, json.dumps(sorted(done | set(keyed))))
    return fresh
