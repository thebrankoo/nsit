"""Where a lesson applies: which lessons a touched path or a person's message brings up.

Path scopes are globs relative to the project folder (`src/billing/**`, `src/*/fees.js`, `*.sql`):
  - `*` and `?` stay inside one folder, `**` crosses folders, `{a,b}` and `[abc]` work;
  - a `[...]` group of two or more characters also matches its own text, so `app/[id]/**` covers the folder
    named `[id]` (Next.js, SvelteKit routes) as well as `app/i/` and `app/d/`; a one-character group (`[a]`, or
    the escape `[[]`) and a negated one (`[!a]`, `[^a]`) are only a class; `app/[id]` with no `/**` covers
    everything inside, like any plain folder name;
  - a name with no slash (`package.json`, `migrations`, `*.sql`) matches in any folder, and `/package.json` (or
    `./package.json`) is only the root one; a slash in the middle (`src/billing`) ties a pattern to the root too;
  - a plain folder name (`src/billing`, `src/billing/`) covers everything inside it.
Task scopes are keywords, matched as whole words in the message, in any case.
Command scopes are regexes, searched in a Bash command or in any one part of it (`cd app && npm test` has
two parts, so `^npm test` covers it).
"""
import os
import re
from functools import lru_cache
from pathlib import Path

MAX_GLOB = 300       # longer patterns are ignored, so no pattern can make matching slow
MAX_DOUBLE_STAR = 4
_GLOB_CHARS = set("*?[{")
_VALUE_FLAGS = {"-C", "--cwd", "--prefix", "--filter", "--workspace", "--dir"}  # flags whose next word is their value
_PLAIN_WORD = re.compile(r"[A-Za-z0-9_./~][A-Za-z0-9_.:/@+,%-]*$")  # a word with no quote, `$`, redirect or glob in it


def is_glob(pattern):
    return any(c in _GLOB_CHARS for c in pattern)


def clean(pattern):
    """A path pattern as the matcher reads it: forward slashes, no leading ./ or /."""
    pattern = pattern.strip().replace("\\", "/")
    while pattern.startswith("./"):
        pattern = pattern[2:]
    return pattern.lstrip("/")


def is_rooted(pattern):
    """True if a path pattern is written with a leading / or ./, which ties it to the project root."""
    return pattern.strip().replace("\\", "/").startswith(("/", "./"))


def any_folder(pattern):
    """True if a path pattern matches by name in any folder: no root anchor and no slash but a final one."""
    return not is_rooted(pattern) and "/" not in clean(pattern).rstrip("/")


def scope_key(pattern):
    """A path pattern as one string that says what it matches: `/src/x` and `src/x` match the same paths,
    `/package.json` and `package.json` do not."""
    return clean(pattern) if any_folder(pattern) else "/" + clean(pattern)


@lru_cache(maxsize=256)
def _compile(raw):
    """The regex for a path glob, or None if the glob is unusable."""
    pattern = clean(raw)
    if not pattern or len(pattern) > MAX_GLOB or pattern.count("**") > MAX_DOUBLE_STAR:
        return None
    anywhere = r"(?:.*/)?" if any_folder(raw) else ""
    if pattern.endswith("/"):
        pattern += "**"
    if not is_glob(pattern):
        return re.compile(anywhere + re.escape(pattern.rstrip("/")) + r"(?:/.*)?\Z", re.S)
    out, i, n, braces = [], 0, len(pattern), 0
    while i < n:
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append(r"(?:.*/)?")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == n:
            out.append(r"(?:/.*)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(r".*")
            i += 2
        elif c == "*":
            out.append(r"[^/]*")
            i += 1
        elif c == "?":
            out.append(r"[^/]")
            i += 1
        elif c == "[":
            j = pattern.find("]", i + 2)
            if j == -1:
                out.append(r"\[")
                i += 1
            else:
                body = pattern[i + 1:j]
                negated = len(body) > 1 and body[0] in "!^"
                inner = (body[1:] if negated else body).replace("\\", r"\\").replace("[", r"\[")  # `[[...x]]`
                if not negated and inner.startswith("^"):
                    inner = "\\" + inner
                cls = "[" + ("^" if negated else "") + inner + "]"
                if negated or len(body) == 1:
                    out.append(cls)
                else:  # `[id]` is also a folder name (Next.js, SvelteKit routes): the class or the text itself
                    out.append("(?:" + cls + "|" + re.escape(pattern[i:j + 1]) + ")")
                i = j + 1
        elif c == "{":
            braces += 1
            out.append("(?:")
            i += 1
        elif c == "}" and braces:
            braces -= 1
            out.append(")")
            i += 1
        elif c == "," and braces:
            out.append("|")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    if braces:
        return None
    last = pattern.rsplit("/", 1)[-1]
    if not any(c in last for c in "*?{"):  # only `[...]` in the last name: `app/[id]` is a folder too
        out.append(r"(?:/.*)?")
    try:
        return re.compile(anywhere + "".join(out) + r"\Z", re.S)
    except re.error:
        return None


def literal_dir(pattern):
    """The folder a glob starts in: the segments before the first one with a wildcard."""
    parts = clean(pattern).split("/")
    keep = []
    for part in parts:
        if is_glob(part):
            break
        keep.append(part)
    return "/".join(keep)


def path_in_scope(rel, globs, folder=False):
    """True if the project-relative path `rel` is covered by one of the lesson's path globs. `folder` is
    for a search of a whole folder (Grep, Glob): it also counts when the folder is where a glob starts."""
    for g in globs:
        if not isinstance(g, str):
            continue
        rx = _compile(g)
        if rx is None:
            continue
        if rx.match(rel) or (folder and rel and literal_dir(g) == rel):
            return True
    return False


def touched(tool_name, tool_input, cwd, root):
    """The (project-relative path, is_folder) a Read, Grep or Glob call looked at, or None."""
    if not isinstance(tool_input, dict):
        return None
    if tool_name == "Read":
        file_path = tool_input.get("file_path")
        return (_relative(file_path, cwd, root), False) if isinstance(file_path, str) else None
    if tool_name not in ("Grep", "Glob"):
        return None
    base = tool_input.get("path")
    if base is not None and not isinstance(base, str):
        return None
    narrow = tool_input.get("pattern") if tool_name == "Glob" else tool_input.get("glob")
    if narrow is not None and not isinstance(narrow, str):
        return None
    start = base or cwd or str(root)
    if narrow:
        prefix = literal_dir(narrow)
        start = "/" + prefix if os.path.isabs(narrow) else os.path.join(start, prefix)
    rel = _relative(start, cwd, root)
    return (rel, True) if rel is not None else None


EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
_EDIT_PATH_KEY = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}


def edit_target(tool_name, tool_input, cwd, root):
    """The project-relative path an Edit, Write, MultiEdit or NotebookEdit is about to change, or None (another
    tool, an odd payload, or a file outside the project)."""
    key = _EDIT_PATH_KEY.get(tool_name)
    if key is None or not isinstance(tool_input, dict) or not isinstance(tool_input.get(key), str):
        return None
    rel = _relative(tool_input[key], cwd, root)
    return rel or None


def _relative(path, cwd, root):
    """`path` relative to the project folder, in posix form ("" for the folder itself); None if it is outside."""
    try:
        full = Path(path) if os.path.isabs(path) else Path(cwd or root) / path
        rel = os.path.relpath(os.path.realpath(full), os.path.realpath(root))
    except (OSError, ValueError):
        return None
    if rel == ".":
        return ""
    if rel == ".." or rel.startswith(".." + os.sep):
        return None
    return rel.replace(os.sep, "/")


_ENV_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PREFIX = re.compile(r"(?:(?:[A-Za-z_][A-Za-z0-9_]*=\S*|sudo|env|time|nice)\s+)+")  # `FOO=1 sudo npm test` runs `npm test`
MAX_COMMAND = 2000   # a longer command is cut, so a pattern never runs over a pasted script


def without_prefix(part):
    """A command part without the `FOO=1 sudo` in front of it."""
    return _PREFIX.sub("", part, count=1)


# `<<WORD`, `<<-WORD`, `<<\WORD`, `<<'WORD'`, `<<"WORD"`. The word starts with a letter, so `1<<2` is a shift.
_HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][^\s;&|<>()'\"\\]*))")


def _skip_heredoc_bodies(command, i, heredocs):
    """The index after the bodies of the heredocs opened on the line that just ended at `i`: each body runs to
    its closing line (the word alone, with tabs in front for `<<-`), or to the end of the command if it has none."""
    for word, dash in heredocs:
        while i < len(command):
            end = command.find("\n", i)
            end = len(command) if end == -1 else end
            line = command[i:end].rstrip("\r")
            i = end + 1
            if (line.lstrip("\t") if dash else line) == word:
                break
    return min(i, len(command))


def command_parts(command):
    """The parts of a Bash command, split at `&&`, `||`, `;`, `|` and new lines that are not inside quotes.
    The lines of a heredoc (`<<EOF`, `<<'EOF'`, `<<"EOF"`, `<<-EOF`) and its closing line are not parts: the
    command that opens it is."""
    parts, cur, quote, i, heredocs = [], [], None, 0, []
    while i < len(command):
        c = command[i]
        if quote:
            quote = None if c == quote else quote
            if c == "\\" and quote == '"':
                cur.append(command[i:i + 2])
                i += 2
                continue
        elif c in "'\"":
            quote = c
        elif c == "\\":
            cur.append(command[i:i + 2])
            i += 2
            continue
        elif c == "#" and (i == 0 or command[i - 1] in " \t\n;&|("):  # a comment runs to the end of the line
            end = command.find("\n", i)
            end = len(command) if end == -1 else end
            cur.append(command[i:end])
            i = end
            continue
        elif command.startswith("$((", i):  # arithmetic: its `<<` is a shift
            end = command.find("))", i)
            end = len(command) if end == -1 else end + 2
            cur.append(command[i:end])
            i = end
            continue
        elif command.startswith("<<<", i):  # a here-string, not a heredoc: don't read its `<<` as one
            cur.append("<<<")
            i += 3
            continue
        elif m := _HEREDOC.match(command, i):
            heredocs.append((m.group(2) or m.group(3) or m.group(4), bool(m.group(1))))
            cur.append(m.group(0))
            i = m.end()
            continue
        elif command.startswith(("&&", "||"), i) or c in ";|\n":
            parts.append("".join(cur))
            cur = []
            i += 2 if command.startswith(("&&", "||"), i) else 1
            if c == "\n" and heredocs:
                i = _skip_heredoc_bodies(command, i, heredocs)
                heredocs = []
            continue
        cur.append(c)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def main_part(command):
    """The part of a command that does the work: the last one that is not a `cd`, without the env assignments
    and `sudo` in front of it (`cd app && FOO=1 npm test` -> `npm test`)."""
    parts = [p for p in command_parts(command) if not re.match(r"cd(\s|$)", p)] or command_parts(command)
    return _PREFIX.sub("", parts[-1], count=1) if parts else ""


@lru_cache(maxsize=256)
def _compile_command(pattern):
    if not pattern.strip() or len(pattern) > MAX_GLOB:
        return None
    try:
        return re.compile(pattern)
    except re.error:
        return None


def command_matches(patterns, command):
    """True if one of a lesson's command regexes is found in the Bash `command`, or in one of its parts (see
    command_parts), with or without the `FOO=1 sudo` in front. A pattern that is not a valid regex covers nothing."""
    if not isinstance(command, str):
        return False
    command = command.strip()[:MAX_COMMAND]
    parts = [command]
    for part in command_parts(command):
        parts += [part, _PREFIX.sub("", part, count=1)]
    for pattern in patterns:
        rx = _compile_command(pattern) if isinstance(pattern, str) else None
        if rx is not None and any(rx.search(part) for part in parts):
            return True
    return False


def _shell_words(part):
    """The words of one command part, split at white space outside quotes. A quoted word keeps its quotes."""
    words, cur, quote, i = [], [], None, 0
    while i < len(part):
        c = part[i]
        if c == "\\" and quote != "'" and i + 1 < len(part):
            cur.append(part[i:i + 2])
            i += 2
            continue
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c.isspace():
            if cur:
                words.append("".join(cur))
                cur = []
            i += 1
            continue
        cur.append(c)
        i += 1
    return words + ["".join(cur)] if cur else words


def command_words(command):
    """What a command is told to do, in order: its program, then its plain arguments that are not flags, up to the
    first argument that is quoted or is not a plain word, and without the value of a few flags that take one (a script after `-c`, a `$(...)`, a redirect). Nothing
    from inside quotes, heredoc bodies or flags comes back, so it names the kind of command, not what it carries."""
    out, value_next = [], False
    for word in _shell_words(main_part(command)):
        if value_next:  # `git -C app push`: `app` is the value of `-C`, not the subcommand
            value_next = False
            continue
        if word.startswith("-"):
            value_next = word in _VALUE_FLAGS
            continue
        if not _PLAIN_WORD.match(word):
            break
        out.append(word)
    return out


def command_hint(command):
    """A command regex a lesson about `command` could use: the program and what it is told to do (its first
    argument that is not a flag, and the next one after `run`, `exec` or `run-script`), as one pattern. Built from plain words
    only (see command_words), never from quoted text."""
    tokens = command_words(command)
    head = tokens[:1]
    if len(tokens) > 1:
        head += tokens[1:3] if tokens[1] in ("run", "exec", "run-script") else tokens[1:2]
    return "^" + " ".join(re.escape(t) for t in head) + "( |$)" if head else ""


def task_matches(keywords, prompt):
    """True if any keyword appears in the message as a whole word, in any case: `cart` is in "fix the cart."
    and "cart-total", not in "cartoon", "carts" or "cart2"."""
    text = prompt.lower()
    for k in keywords:
        if isinstance(k, str) and k.strip() and re.search(
                r"(?<![a-z0-9])" + re.escape(k.strip().lower()) + r"(?![a-z0-9])", text):
            return True
    return False
