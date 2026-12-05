"""Instruction files: find the lines of `CLAUDE.md` and `.claude/rules/` that need fixing (ADR 0002).

The plugin never appends a lesson to an instruction file and never writes to one at all: it only finds what to
fix, and Claude fixes it in place with its Edit tool, so the person approves each edit. Three kinds of line:

  - contradicted: an active lesson may say the opposite ("Use npm" against a lesson "Use pnpm"). The same
    signals as between two lessons (conflicts.py), plus rival tools (npm / pnpm / yarn) and the lesson's
    target named in the line. Over-reporting is the safe side: Claude reads both and decides;
  - moved: the line names a path that no longer exists, with where git or the file name says it went;
  - duplicate: two lines say the same thing, in one file or two.
"""
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from . import conflicts
from . import redact

FILES = ("CLAUDE.md", ".claude/CLAUDE.md")
RULES_DIR = ".claude/rules"
MAX_FILES = 60
MAX_BYTES = 256 * 1024
MAX_SHOWN = 160
MAX_NEW_PLACES = 3

# Tools that do the same job: a line naming one and a lesson naming another are about the same choice.
ALTERNATIVES = [
    {"npm", "pnpm", "yarn", "bun"},
    {"pip", "pipenv", "poetry", "uv", "conda"},
    {"jest", "vitest", "mocha", "ava"},
    {"black", "ruff", "autopep8", "yapf"},
    {"eslint", "biome"},
    {"webpack", "vite", "esbuild", "rollup", "parcel"},
    {"make", "just", "task"},
]

_FILE_EXTENSIONS = frozenset(
    "json js jsx mjs cjs ts tsx py md yml yaml toml cfg ini sh rb go rs java kt swift css scss html txt lock sql "
    "c h cpp xml env gradle".split())
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_FENCE = re.compile(r"^\s*(```|~~~)")
_TAG_ONLY = re.compile(r"^\s*</?[\w-]+>\s*$")
_BACKTICKED = re.compile(r"`([^`\n]+)`")
_BARE_PATH = re.compile(r"(?<![\w`/.~@$-])((?:[\w.-]+/)+[\w.-]*)")
_NOT_A_PATH = re.compile(r"[\s*?\[\]{}<>$|\\=:;,()'\"]|^[-~@/]")
_TOKEN = re.compile(r"[a-z0-9]+")


class Line:
    def __init__(self, file, number, text, paths):
        self.file, self.number, self.text, self.paths = file, number, text, paths

    @property
    def where(self):
        return f"{self.file}:{self.number}"

    def as_lesson(self):
        """The line shaped like a lesson, so the lesson-to-lesson word search can compare them."""
        return {"rule": plain(self.text)}


def plain(text):
    """A line without its list marker or markdown decoration."""
    text = _BULLET.sub("", text.strip())
    return re.sub(r"[`*_]", "", text).strip()


# --- reading the files --------------------------------------------------------------------------

def instruction_files(root):
    root = Path(root)
    found = [root / f for f in FILES if (root / f).is_file()]
    rules = root / RULES_DIR
    if rules.is_dir():
        found += sorted(p for p in rules.rglob("*.md") if p.is_file())[:MAX_FILES]
    return found


def lines(root):
    """Every instruction line of the project: [Line]. A file that cannot be read is left out."""
    root = Path(root)
    out = []
    for path in instruction_files(root):
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_text(errors="replace")
        except OSError:
            continue
        out += _file_lines(path.relative_to(root).as_posix(), text)
    return out


def _file_lines(rel, text):
    raw = text.splitlines()
    start, paths = 0, []
    if raw and raw[0].strip() == "---":  # frontmatter: not instructions, but it can scope the file
        for i, line in enumerate(raw[1:], 1):
            if line.strip() == "---":
                paths = _frontmatter_paths(raw[1:i])
                start = i + 1
                break
    out, fenced, comment = [], False, False
    for number, line in enumerate(raw[start:], start + 1):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        stripped = line.strip()
        if comment or stripped.startswith("<!--"):
            comment = "-->" not in stripped
            continue
        if fenced or not stripped or stripped.startswith("#") or _TAG_ONLY.match(stripped) \
                or set(stripped) <= set("|-: "):
            continue
        if len(plain(stripped).split()) >= 2:
            out.append(Line(rel, number, stripped, paths))
    return out


def _frontmatter_paths(block):
    """The globs of a rules file's `paths:` (a list, an inline list or a comma-separated text)."""
    paths, listing = [], False
    for line in block:
        key, sep, value = line.partition(":")
        if sep and key.strip() == "paths":
            listing = True
            value = value.strip()
            if value:
                paths += [p.strip().strip("'\"") for p in value.strip("[]").split(",") if p.strip()]
        elif listing and line.lstrip().startswith("-"):
            paths.append(line.lstrip()[1:].strip().strip("'\""))
        elif listing and line.strip():
            listing = False
    return [p for p in paths if p]


# --- contradictions -----------------------------------------------------------------------------

def _tokens(text):
    return set(_TOKEN.findall(text.lower()))


def _rivals(line_text, rule_text):
    """The tools the line and the rule each name from one group of alternatives, if they chose different
    ones (and the rule does not name the line's own choice too), else None."""
    mine, theirs = _tokens(line_text), _tokens(rule_text)
    for group in ALTERNATIVES:
        a, b = mine & group, theirs & group
        if a and b and not (a & b):
            return sorted(a), sorted(b)
    return None


def _scopes_meet(line, fm):
    wanted = [p for p in ((fm.get("scope") or {}).get("paths") or []) if isinstance(p, str)]
    if not line.paths or not wanted:
        return True
    return any(conflicts.paths_meet(x, y) for x in line.paths for y in wanted)


def _why(line, fm):
    """Why this line may contradict or repeat the lesson, or None."""
    rule, target = fm.get("rule") or "", fm.get("target") or ""
    text = plain(line.text)
    if conflicts.norm(text) == conflicts.norm(rule):
        return None  # the lesson's own words: nothing says the opposite
    rivals = _rivals(text, f"{rule} {target}")
    if rivals:
        return f"the line names {', '.join(rivals[0])} where the lesson names {', '.join(rivals[1])}"
    common = conflicts.shared_words(line.as_lesson(), fm)
    if common:
        return "shares " + ", ".join(common)
    if len(target.strip()) >= 3 and target.strip().casefold() in text.casefold():
        return f'the line is about "{target.strip()}", the lesson\'s target'
    return None


def contradicted(instruction_lines, active):
    """[{"line": Line, "lesson": fm, "why": str}] for every instruction line that may contradict or repeat an
    active lesson (`active` is [(path, lesson)])."""
    found = []
    for line in instruction_lines:
        for _, fm in active:
            if not _scopes_meet(line, fm):
                continue
            why = _why(line, fm)
            if why:
                found.append({"line": line, "lesson": fm, "why": why})
    return found


# --- duplicates ---------------------------------------------------------------------------------

def _same_line(a, b):
    ta, tb = conflicts.norm(plain(a.text)), conflicts.norm(plain(b.text))
    if ta == tb:
        return True
    wa, wb = conflicts.words(a.as_lesson()), conflicts.words(b.as_lesson())
    return len(wa) >= 3 and len(wb) >= 3 and len(wa & wb) / len(wa | wb) >= 0.8


def duplicates(instruction_lines):
    """Groups of two or more lines that say the same thing: [[Line, ...]]."""
    groups = []
    for line in instruction_lines:
        for group in groups:
            if _same_line(group[0], line):
                group.append(line)
                break
        else:
            groups.append([line])
    return [g for g in groups if len(g) > 1]


# --- moved paths --------------------------------------------------------------------------------

def named_paths(text):
    """The paths a line names: in backticks, or written with a slash and an ending (`src/app.js`, `docs/`)."""
    found = []
    for token in _BACKTICKED.findall(text):
        token = token.strip().rstrip(".,;:")
        if _is_path(token, backticked=True) and token not in found:
            found.append(token)
    bare = _BACKTICKED.sub(" ", text)
    for m in _BARE_PATH.finditer(bare):
        if bare[m.end():m.end() + 1] in tuple("*?[{"):  # a glob, not a path
            continue
        token = m.group(1).rstrip(".,;:")
        if (token.endswith("/") or _extension(token)) and _is_path(token, backticked=False) and token not in found:
            found.append(token)
    return found


def _extension(token):
    name = token.rstrip("/").rsplit("/", 1)[-1]
    return name.rpartition(".")[2].lower() if "." in name.strip(".") else ""


def _is_path(token, backticked):
    if not token or "://" in token or _NOT_A_PATH.search(token):
        return False
    if "/" in token:
        return True
    return backticked and _extension(token) in _FILE_EXTENSIONS


def missing_paths(root, instruction_lines):
    """[(Line, path)] for each path a line names that does not exist in the project."""
    root = Path(root)
    out = []
    for line in instruction_lines:
        for p in named_paths(plain_keep_ticks(line.text)):
            try:
                if not (root / p).exists():
                    out.append((line, p))
            except OSError:
                continue
    return out


def plain_keep_ticks(text):
    """The line without its list marker only: backticks mark the paths."""
    return _BULLET.sub("", text.strip())


def _git(root, *args):
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


@lru_cache(maxsize=4)
def _renames(root):
    """[(old, new)] file renames in git history, oldest first (looked up once per run)."""
    out = []
    text = _git(root, "log", "--diff-filter=R", "-M", "--name-status", "--format=")
    for row in text.splitlines():
        parts = row.split("\t")
        if len(parts) == 3 and parts[0].startswith("R"):
            out.append((parts[1], parts[2]))
    return out[::-1]


def new_places(root, path):
    """Where a missing path went: its git rename history first, then files of the same name. [] if unknown."""
    root = Path(root)
    path = path.rstrip("/")
    renames = _renames(str(root))
    current = path
    for old, new in renames:
        if old == current:
            current = new
    if current != path and (root / current).exists():
        return [current]
    moved = _moved_folder(root, path, renames)
    if moved:
        return [moved]
    name = path.rsplit("/", 1)[-1]
    here = [f for f in _git(root, "ls-files", "-co", "--exclude-standard").splitlines()
            if f.rsplit("/", 1)[-1] == name and f != path]
    return here[:MAX_NEW_PLACES]


def _moved_folder(root, folder, renames):
    for old, new in renames:
        if old.startswith(folder + "/"):
            tail = old[len(folder):]
            if new.endswith(tail) and (root / new[:-len(tail)]).is_dir():
                return new[:-len(tail)]
    return None


# --- the report ---------------------------------------------------------------------------------

def show(text):
    """A line for the report: redacted, shortened, or withheld if it still looks like a secret."""
    text = redact.redact(plain_keep_ticks(text))
    try:
        redact.guard(text, "line")
    except redact.SecretRefused:
        return "(withheld: it holds something that looks like a secret)"
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN - 1].rstrip() + "…"


def _rule(fm):
    try:
        return show(redact.clean(fm, free={"rule"}).get("rule") or "")
    except redact.SecretRefused:
        return "(withheld: it holds something that looks like a secret)"


def report(root, active):
    """What `nsit fix-instructions` prints: the lines to fix and how, or that all is clean."""
    root = Path(root)
    found = lines(root)
    clashes = contradicted(found, active)
    moved = missing_paths(root, found)
    twins = duplicates(found)
    if not (clashes or moved or twins):
        n = len({ln.file for ln in found})
        return (f"The instruction file{'s' if n != 1 else ''} looks clean: no line contradicts a lesson, names a path "
                f"that is gone or repeats another line ({len(found)} line{'s' if len(found) != 1 else ''} in "
                f"{n} file{'s' if n != 1 else ''}).\n")
    out = ["Instruction lines to fix. Edit each one in place with the Edit tool, so the person approves the edit. "
           "Never add a lesson to CLAUDE.md or .claude/rules/: lessons live in .claude/nsit/ only.\n"]
    if clashes:
        out.append("\nA lesson may contradict (or repeat) these lines:\n")
        for c in clashes:
            fm = c["lesson"]
            out.append(f"  {c['line'].where}  {show(c['line'].text)}\n"
                       f"      {fm.get('id')} says: {_rule(fm)}  [{c['why']}]\n"
                       f"      If the lesson is the newer word, replace this line with the lesson's rule (one line, "
                       f"same place). If the line is about something else, leave it.\n")
    if moved:
        out.append("\nThese lines name a path that is gone:\n")
        for line, path in moved:
            places = new_places(root, path)
            out.append(f"  {line.where}  {show(line.text)}\n"
                       + (f"      `{path}` no longer exists; it moved to {', '.join('`' + p + '`' for p in places)}. "
                          f"Update the path in that line.\n" if places else
                          f"      `{path}` no longer exists and nothing of that name was found. Fix the path, or "
                          f"delete the line if it is obsolete.\n"))
    if twins:
        out.append("\nThese lines say the same thing: keep one and delete the others (merge any extra detail "
                   "into the one you keep):\n")
        for group in twins:
            out.append("  " + "\n  ".join(f"{ln.where}  {show(ln.text)}" for ln in group) + "\n")
    return "".join(out)


def pointer(root, new_lessons):
    """What `nsit add` says after recording `new_lessons` ([(path, lesson)]) when instruction lines may
    contradict them, or "" (also when the files cannot be read: recording a lesson never fails for this)."""
    try:
        clashes = contradicted(lines(root), new_lessons)
    except Exception:  # an unreadable or odd instruction file must not undo a recorded lesson
        return ""
    if not clashes:
        return ""
    shown = "".join(f"  {c['line'].where}  {show(c['line'].text)}  [{c['why']}]\n" for c in clashes[:3])
    return ("This instruction line may contradict the new lesson:\n" + shown
            + "If the lesson is the newer word, replace that line in place with the lesson's rule (Edit tool: the "
              "person approves it). Do not add the lesson to CLAUDE.md or .claude/rules/. "
              "`nsit fix-instructions` lists every line to fix.\n")
