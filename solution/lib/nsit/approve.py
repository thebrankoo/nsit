"""Which Bash commands are exact `nsit` invocations, safe to auto-approve.

The whole command string is checked, never a prefix: `nsit add; rm -rf x` or `echo x && nsit add` are not
approved. Allowed shapes:

    nsit <subcommand> [plain args]
    nsit <subcommand> [plain args] <<'EOF'
    <any text, which bash does not expand because the delimiter is quoted>
    EOF

The program word is `nsit` or the full path of this plugin's own `bin/nsit`, bare or in one matching pair of
quotes, and nothing else: a stray quote there lets the shell read the rest of the line as more commands (#43).
`tests/test_approve_shell.py` runs every shape this accepts in bash and zsh to check it is one `nsit` call.
"""
import os
import re

SUBCOMMANDS = {"add", "list", "help", "skip", "discard", "end", "fix-instructions"}  # the ones the CLI has; later tickets add theirs
# A quoted argument may hold anything bash leaves alone inside the quotes: no `$`, backtick, `\` or `!` in
# double quotes, no `'` in single quotes. That lets a reason be a sentence: nsit skip --reason "a one-off".
_ARG = (r"(?:--?[A-Za-z][\w-]*(?:=[\w.:/@+-]+)?|[A-Za-z0-9][\w.:/@+-]*"
        r"|\"[^\"$`\\!\n]*\"|'[^'\n]*')")
_HEAD = re.compile(
    r"^(?P<prog>[^\s'\"]+|'[^']+'|\"[^\"$`\\]+\")"
    r" +(?P<sub>[a-z-]+)"
    r"(?P<args>(?: +" + _ARG + r")*)"
    r"(?: *<< *'(?P<delim>[A-Za-z_][A-Za-z0-9_]*)')?"
    r" *$"
)
_PLAIN_PATH = re.compile(r"[\w./@+-]+", re.ASCII)
OWN_CLI = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "bin", "nsit"))


def is_exact_nsit(command):
    if not isinstance(command, str):
        return False
    # Only what the shell itself skips: Python's strip() would also drop NBSP, \v, \x1c and the like, which
    # the shell keeps as part of the program word.
    command = command.lstrip(" \t\n").rstrip("\n")
    head, newline, rest = command.partition("\n")
    m = _HEAD.match(head)
    if not m or m.group("sub") not in SUBCOMMANDS or not _is_nsit(m.group("prog")):
        return False
    delim = m.group("delim")
    if not delim:
        return not newline  # a single line, nothing after it
    lines = rest.split("\n")
    if lines[-1] != delim:  # the shell ends a heredoc only on a line that is exactly the delimiter
        return False
    # the delimiter must not end the heredoc early, leaving more commands after it
    return all(line.strip() != delim for line in lines[:-1])


def _is_nsit(prog):
    """`nsit` or this plugin's own CLI path, bare or in one matching pair of quotes. Exact: no path resolving,
    so no symlink or `..` stands in for it, and no quote character the shell would read differently. The bare
    path counts only if the shell would not split or expand it (an install folder named with `;` or `$`)."""
    if len(prog) >= 2 and prog[0] == prog[-1] and prog[0] in "'\"":
        return prog[1:-1] in ("nsit", OWN_CLI)
    return prog == "nsit" or (prog == OWN_CLI and _PLAIN_PATH.fullmatch(prog) is not None)
