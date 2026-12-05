"""Which Bash commands are exact `nsit` invocations, safe to auto-approve.

The whole command string is checked, never a prefix: `nsit add; rm -rf x` or `echo x && nsit add` are not
approved. Allowed shapes:

    nsit <subcommand> [plain args]
    nsit <subcommand> [plain args] <<'EOF'
    <any text, which bash does not expand because the delimiter is quoted>
    EOF

`nsit` may also be the full path of this plugin's own `bin/nsit`.
"""
import os
import re

SUBCOMMANDS = {"add", "list", "help", "skip", "discard", "end", "fix-instructions"}  # the ones the CLI has; later tickets add theirs
# A quoted argument may hold anything bash leaves alone inside the quotes: no `$`, backtick, `\` or `!` in
# double quotes, no `'` in single quotes. That lets a reason be a sentence: nsit skip --reason "a one-off".
_ARG = (r"(?:--?[A-Za-z][\w-]*(?:=[\w.:/@+-]+)?|[A-Za-z0-9][\w.:/@+-]*"
        r"|\"[^\"$`\\!\n]*\"|'[^'\n]*')")
_HEAD = re.compile(
    r"^(?P<prog>\S+|'[^']+'|\"[^\"$`\\]+\")"
    r" +(?P<sub>[a-z-]+)"
    r"(?P<args>(?: +" + _ARG + r")*)"
    r"(?: *<< *'(?P<delim>[A-Za-z_][A-Za-z0-9_]*)')?"
    r" *$"
)
OWN_CLI = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "bin", "nsit"))


def is_exact_nsit(command):
    if not isinstance(command, str):
        return False
    command = command.strip()
    head, newline, rest = command.partition("\n")
    m = _HEAD.match(head)
    if not m or m.group("sub") not in SUBCOMMANDS or not _is_nsit(m.group("prog")):
        return False
    delim = m.group("delim")
    if not delim:
        return not newline  # a single line, nothing after it
    lines = rest.split("\n")
    if not lines or lines[-1].rstrip() != delim:
        return False
    # the delimiter must not end the heredoc early, leaving more commands after it
    return all(line.strip() != delim for line in lines[:-1])


def _is_nsit(prog):
    prog = prog.strip("'\"")
    return prog == "nsit" or (os.path.isabs(prog) and os.path.realpath(prog) == OWN_CLI)
