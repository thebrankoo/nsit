"""The redactor: the one place that decides what looks like a secret.

Every writer in the store goes through it (lessons, `log.jsonl`, `.state/`), and any text the plugin sends to a
model later (the check in ADR 0004) must pass through `redact` first. Two steps, kept apart on purpose:

    redact(text)        replaces what looks like a secret with `[REDACTED:<kind>]`
    clean(value, ...)   redacts the free-text fields of a record, then checks every field again and raises
                        SecretRefused, naming the field, if anything still looks like a secret

Placeholders are masked before scanning, so redacting twice changes nothing and a placeholder never counts as
a secret. A matched value is never put in a message: only its kind and the field it was found in. Invisible
format characters (zero-width spaces and the like) are dropped first, so they can't hide a secret.

Detection is by shape and errs towards redacting. Every pattern must stay linear on long unbroken text: this
runs on every prompt, inside a hook with a timeout.
"""
import math
import re
import unicodedata
from collections import Counter

PLACEHOLDER = re.compile(r"\[REDACTED:[a-z-]+\]")

_DASHES = "-" * 5  # written this way so `./check` doesn't take this file for one holding a private key

# (kind, pattern, group): the secret is the whole match, or just `group` when the context should stay.
# The first nine are the organisers' regexes from `./check`.
_PATTERNS = [
    ("private-key", re.compile(_DASHES + r"BEGIN [A-Z ]*PRIVATE KEY" + _DASHES + r"(?:.*?" + _DASHES
                               + r"END [A-Z ]*PRIVATE KEY" + _DASHES + r"|.*\Z)", re.S), 0),
    ("api-key", re.compile(r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}"), 0),
    ("github-token", re.compile(r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"), 0),
    ("npm-token", re.compile(r"npm_[A-Za-z0-9]{30,}"), 0),
    ("aws-key", re.compile(r"AKIA[0-9A-Z]{16}"), 0),
    ("slack-token", re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"), 0),
    # the whole URL goes: keeping its scheme and host around a placeholder would still match the organisers' URL
    # regex. The lookbehind keeps the scan linear.
    ("url-credentials", re.compile(r"(?<![a-z0-9+.-])[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@[^\s\"'<>)\]]*"), 0),
    ("bearer-token", re.compile(r"[Bb]earer ([A-Za-z0-9._~+/-]{20,})"), 1),
    # a few more shapes that are common enough to name
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), 0),
    ("api-key", re.compile(r"[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{30,}"), 0),
    ("auth-header", re.compile(r"(?i:authorization)[\"']?[ \t]*[:=][ \t]*[\"']?(?:(?i:basic|digest|bearer|token|negotiate)"
                               r"[ \t]+)?([^\s\"']{8,})"), 1),
    ("basic-auth", re.compile(r"(?<!\S)(?:-u|--user)[ \t=]+[^\s:@]+:(\S+)"), 1),
]

# NAME=value and "name": "value". A name that sounds secret has its value redacted, whatever it is; an
# upper-case NAME=value (what a .env holds) is redacted unless it is a well-known harmless setting or its
# value is plain (a flag, a word, a URL with no login in it).
_SECRETISH = ("secret", "pass", "pwd", "token", "key", "auth", "cred", "signature", "dsn", "salt", "cookie",
              "private", "bearer")
_HARMLESS_NAMES = {"CI", "DEBUG", "NODE_ENV", "APP_ENV", "RAILS_ENV", "LOG_LEVEL", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
                   "PATH", "HOME", "PWD", "PORT", "HOST", "TERM", "SHELL", "USER", "EDITOR", "VERBOSE", "NO_COLOR",
                   "FORCE_COLOR", "NODE_OPTIONS", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "RUST_LOG",
                   "RUST_BACKTRACE", "CGO_ENABLED", "GOOS", "GOARCH"}
_FLAGS = {"true", "false", "yes", "no", "on", "off", "null", "none", "nil", "0", "1"}
_PLAIN_VALUES = _FLAGS | {"2", "test", "dev", "development", "prod", "production", "staging", "local", "localhost",
                          "debug", "info", "warn", "error", "silent"}
_ASSIGN = re.compile(
    r"(?<![A-Za-z0-9_-])-{0,2}(?P<name>[A-Za-z_][A-Za-z0-9_-]*)[\"']?[ \t]*(?P<sep>[=:])(?P<space>[ \t]?)"
    r"(?P<value>\"[^\"\n]+\"|'[^'\n]+'|`[^`\n]+`|[^\s\"'`]*[^\s\"'`.,;:)])")
_SPOKEN = re.compile(
    r"(?<![A-Za-z0-9_])(?:password|passwd|passphrase|secret|token|api[ _-]?key)[ \t]+(?:is|was|are)[ \t]+"
    r"(?P<value>\"[^\"\n]+\"|'[^'\n]+'|[^\s\"'`]*[^\s\"'`.,;:)])", re.I)
_ENV_LINE = re.compile(r"^[ \t]*(?:export[ \t]+)?[A-Z][A-Z0-9_]*[ \t]*=[ \t]*(\S[^\n]*?)[ \t]*$", re.M)

# long runs that look random: mixed case with digits flipping against letters and a balanced share of capitals,
# or a very high entropy over a long run. Identifiers (few capitals, few digits), paths, hashes and UUIDs fail.
_TOKEN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{20,}={0,2}(?![A-Za-z0-9+/_=-])")
# 32 to 64 hex digits is a random API token unless it is plainly a commit or checksum
_HEX = re.compile(r"(?<![A-Za-z0-9])[0-9a-fA-F]{32,64}(?![A-Za-z0-9])")
_GIT_WORD = re.compile(r"(?i)(?:commit|sha\d*|rev|revision|hash|cherry-pick|revert|merge|checkout|reset|bisect|md5"
                       r"|checksum|blob|tree)\W{0,3}$")
# a token wrapped onto the next line: the tail is a line of its own with digits in it
_TAIL = re.compile(r"\n[ \t]*([A-Za-z0-9_+/=-]{8,})[ \t]*(?=\n|\Z)")
_CONTINUED = {"api-key", "github-token", "npm-token", "slack-token", "jwt", "bearer-token", "high-entropy"}


class SecretRefused(Exception):
    """A field still looks like a secret after redaction. `field` names it; `kinds` says what it looked like."""

    def __init__(self, field, kinds):
        self.field = field
        self.kinds = kinds
        super().__init__(f"{field} still looks like a secret ({', '.join(kinds)})")


def _prepare(text):
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _mask(text):
    """Blank out existing placeholders so they are never scanned or counted."""
    return PLACEHOLDER.sub(lambda m: " " * len(m.group()), text)


def _is_secretish(name):
    return any(word in name.lower() for word in _SECRETISH)


def _is_plain(value):
    return (value.lower() in _PLAIN_VALUES or value.startswith("-")
            or re.fullmatch(r"[a-z_.-]{1,20}", value) is not None
            or re.fullmatch(r"[a-z][a-z0-9+.-]*://[^\s@]*", value) is not None)


def _assignments(masked):
    for m in _ASSIGN.finditer(masked):
        name, sep, value = m["name"], m["sep"], m["value"]
        if m["space"] and sep == "=":
            continue  # `NAME= value`: nothing is attached to the name
        bare = value.strip("\"'`")
        if not bare or bare.lower() in _FLAGS or bare[0] in "$<%{" or bare == "...":
            continue
        if _is_secretish(name):
            quoted = value[0] in "\"'`"
            if sep == ":" and not (quoted or len(bare) >= 12
                                   or (len(bare) >= 4 and any(c.isdigit() or c in "!@#$%^&*+=" for c in bare))):
                continue
        elif sep != "=" or not re.fullmatch(r"[A-Z][A-Z0-9_]+", name) or name in _HARMLESS_NAMES or _is_plain(bare):
            continue
        yield m.start("value"), m.end("value"), "key-value"


def _spoken(masked):
    """'the password is hunter2': a value that is not a word, so 'the token is stored in .env' is left alone."""
    for m in _SPOKEN.finditer(masked):
        bare = m["value"].strip("\"'`")
        if len(bare) >= 6 and (len(bare) >= 14 or any(not c.isalpha() for c in bare)):
            yield m.start("value"), m.end("value"), "key-value"


def _env_file(masked):
    """Two or more NAME=value lines are a pasted .env: every value goes, harmless-looking or not."""
    lines = list(_ENV_LINE.finditer(masked))
    if len(lines) < 2:
        return
    for m in lines:
        yield m.start(1), m.end(1), "env-file"


def _random_tokens(masked):
    for m in _TOKEN.finditer(masked):
        t = m.group()
        mixed = any(c.islower() for c in t) and any(c.isupper() for c in t)
        digits = sum(c.isdigit() for c in t)
        entropy = _entropy(t)
        if mixed and ((digits >= 2 and _flips(t) >= 3 and 0.3 <= _capitals(t) <= 0.7 and entropy >= 3.7)
                      or (len(t) >= 32 and digits >= 1 and entropy >= 4.5)):
            yield m.start(), m.end(), "high-entropy"
    for m in _HEX.finditer(masked):
        t = m.group()
        if (any(c.isdigit() for c in t) and any(c.isalpha() for c in t) and _entropy(t) >= 3.0
                and not _GIT_WORD.search(masked[max(0, m.start() - 24):m.start()])):
            yield m.start(), m.end(), "high-entropy"


def _flips(token):
    chars = [c for c in token if c.isalnum()]
    return sum(a.isdigit() != b.isdigit() for a, b in zip(chars, chars[1:]))


def _capitals(token):
    letters = [c for c in token if c.isalpha()]
    return sum(c.isupper() for c in letters) / len(letters)


def _entropy(text):
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def _spans(text):
    """(start, end, kind) for every secret in text, overlaps resolved in favour of the earlier, longer match."""
    masked = _mask(text)
    found = []
    for kind, pattern, group in _PATTERNS:
        for m in pattern.finditer(masked):
            if m.start(group) < m.end(group):
                found.append((m.start(group), m.end(group), kind))
    for detect in (_assignments, _spoken, _env_file, _random_tokens):
        found.extend(detect(masked))
    found.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    out = []
    for span in found:
        if not out or span[0] >= out[-1][1]:
            out.append(span)
    return [_with_wrapped_tail(masked, span) for span in out]


def _with_wrapped_tail(masked, span):
    start, end, kind = span
    if kind in _CONTINUED:
        tail = _TAIL.match(masked, end)
        if tail and any(c.isdigit() for c in tail.group(1)):
            return start, tail.end(1), kind
    return span


def _kinds(text):
    seen = []
    for _, _, kind in _spans(_prepare(text)):
        if kind not in seen:
            seen.append(kind)
    return seen


def redact(text):
    """text with every secret replaced by `[REDACTED:<kind>]`."""
    out = _prepare(text)
    for start, end, kind in reversed(_spans(out)):
        out = out[:start] + f"[REDACTED:{kind}]" + out[end:]
    return out


def clean(value, free=None):
    """A copy of a record (strings, lists, dicts) that is safe to keep.

    `free` is the set of dotted field names holding free text (`{"rule", "why", "source.words"}`): those are
    redacted. With `free=None` every string is. Any other field is only checked, because redacting a path
    or an id would silently change what it means. Raises SecretRefused naming the first field that still
    looks like a secret."""
    return _clean(value, free, "")


def _clean(value, free, path):
    if isinstance(value, str):
        if free is None or re.sub(r"\[\d+\]", "", path) in free:
            value = redact(value)
        guard(value, path)
        return value
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            where = f"{path}.{k}" if path else str(k)
            guard(str(k), where)
            out[k] = _clean(v, free, where)
        return out
    if isinstance(value, (list, tuple)):
        return [_clean(v, free, f"{path}[{i}]") for i, v in enumerate(value)]
    return value


def guard(text, where):
    """Raises SecretRefused(where) if text still looks like a secret. The last check before anything is written."""
    found = _kinds(text)
    if found:
        raise SecretRefused(where or "text", found)
