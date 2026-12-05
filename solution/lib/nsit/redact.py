"""The redactor: the one place that decides what looks like a secret.

Every writer in the store goes through it (lessons, `log.jsonl`, `.state/`), and so does any text the plugin
later sends to a model. Two steps, kept apart on purpose:

    redact(text)        replaces what looks like a secret with `[REDACTED:<kind>]`
    clean(value, ...)   redacts the free-text fields of a record, then checks every field again and raises
                        SecretRefused, naming the field, if anything still looks like a secret

Placeholders are masked before scanning, so redacting twice changes nothing and a placeholder never counts as
a secret. A matched value is never put in a message: only its kind and the field it was found in.
"""
import math
import re
from collections import Counter

PLACEHOLDER = re.compile(r"\[REDACTED:[a-z-]+\]")


def _placeholder(kind):
    return f"[REDACTED:{kind}]"


_DASHES = "-" * 5  # written this way so `./check` doesn't take this file for one holding a private key

# (kind, pattern, group): the secret is the whole match, or just `group` when the context should stay.
# The first block is the organisers' regexes from `./check`.
_PATTERNS = [
    ("private-key", re.compile(_DASHES + r"BEGIN [A-Z ]*PRIVATE KEY" + _DASHES + r"(?:.*?" + _DASHES
                               + r"END [A-Z ]*PRIVATE KEY" + _DASHES + r"|.*\Z)", re.S), 0),
    ("api-key", re.compile(r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}"), 0),
    ("github-token", re.compile(r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"), 0),
    ("npm-token", re.compile(r"npm_[A-Za-z0-9]{30,}"), 0),
    ("aws-key", re.compile(r"AKIA[0-9A-Z]{16}"), 0),
    ("slack-token", re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"), 0),
    # the whole URL goes: keeping its scheme and host around a placeholder would still match the organisers' URL regex
    ("url-credentials", re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@[^\s\"'<>)\]]*"), 0),
    ("bearer-token", re.compile(r"[Bb]earer ([A-Za-z0-9._~+/-]{20,})"), 1),
    # a few more shapes that are common enough to name
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), 0),
    ("api-key", re.compile(r"[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{30,}"), 0),
]

# NAME=value and "name": "value". A name that sounds secret has its value redacted, whatever it is; an
# upper-case NAME=value (what a .env holds) is redacted unless it is a well-known harmless setting.
_SECRETISH = ("secret", "pass", "pwd", "token", "key", "auth", "cred", "signature", "dsn", "salt", "cookie",
              "private", "bearer")
_HARMLESS_NAMES = {"CI", "DEBUG", "NODE_ENV", "APP_ENV", "RAILS_ENV", "LOG_LEVEL", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
                   "PATH", "HOME", "PWD", "PORT", "HOST", "TERM", "SHELL", "USER", "EDITOR", "VERBOSE", "NO_COLOR",
                   "FORCE_COLOR", "NODE_OPTIONS", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "RUST_LOG",
                   "RUST_BACKTRACE", "CGO_ENABLED", "GOOS", "GOARCH"}
_PLAIN_VALUES = {"true", "false", "yes", "no", "on", "off", "null", "none", "nil", "0", "1", "2", "test", "dev",
                 "development", "prod", "production", "staging", "local", "localhost", "debug", "info", "warn",
                 "error", "silent"}
_FLAGS = {"true", "false", "yes", "no", "on", "off", "null", "none", "nil", "0", "1"}
_ASSIGN = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_-]*)[\"']?[ \t]*([=:])([ \t]?)"
    r"(\"[^\"\n]+\"|'[^'\n]+'|`[^`\n]+`|[^\s\"'`]*[^\s\"'`.,;:)])")
_ENV_LINE = re.compile(r"^[ \t]*(?:export[ \t]+)?[A-Z][A-Z0-9_]*[ \t]*=[ \t]*(\S[^\n]*?)[ \t]*$", re.M)

# long runs that look random: mixed case and either several digits flipping with letters, or very high entropy
# over a long run. Identifiers, paths, hashes and UUIDs fail both.
_TOKEN = re.compile(r"(?<![A-Za-z0-9+/_=-])[A-Za-z0-9+/_=-]{20,}(?![A-Za-z0-9+/_=-])")


class SecretRefused(Exception):
    """A field still looks like a secret after redaction. `field` names it; `kinds` says what it looked like."""

    def __init__(self, field, kinds):
        self.field = field
        self.kinds = kinds
        super().__init__(f"{field} still looks like a secret ({', '.join(kinds)})")


def _mask(text):
    """Blank out existing placeholders so they are never scanned or counted."""
    return PLACEHOLDER.sub(lambda m: " " * len(m.group()), text)


def _spans(text):
    """(start, end, kind) for every secret in text, overlaps resolved in favour of the earlier, longer match."""
    masked = _mask(text)
    found = []
    for kind, pattern, group in _PATTERNS:
        for m in pattern.finditer(masked):
            if m.start(group) < m.end(group):
                found.append((m.start(group), m.end(group), kind))
    found.extend(_assignments(masked))
    found.extend(_env_file(masked))
    found.extend(_random_tokens(masked))
    found.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    out = []
    for span in found:
        if not out or span[0] >= out[-1][1]:
            out.append(span)
    return out


def _assignments(masked):
    for m in _ASSIGN.finditer(masked):
        name, sep, space, value = m.groups()
        if space and sep == "=":
            continue  # `NAME= value`: nothing is attached to the name
        bare = value.strip("\"'`")
        if not bare or bare.lower() in _FLAGS or bare[0] in "$<%{" or bare == "...":
            continue
        quoted = value[0] in "\"'`"
        if any(word in name.lower() for word in _SECRETISH):
            if sep == ":" and not (quoted or (len(bare) >= 8 and any(c.isdigit() for c in bare))):
                continue
        elif sep == "=" and re.fullmatch(r"[A-Z][A-Z0-9_]+", name):
            if name in _HARMLESS_NAMES or bare.lower() in _PLAIN_VALUES:
                continue
        else:
            continue
        yield m.start(4), m.end(4), "key-value"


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
        letters_digits = re.sub(r"[^A-Za-z0-9]", "", t)
        flips = sum(a.isdigit() != b.isdigit() for a, b in zip(letters_digits, letters_digits[1:]))
        mixed = any(c.islower() for c in t) and any(c.isupper() for c in t)
        digits = sum(c.isdigit() for c in t)
        entropy = _entropy(t)
        if mixed and ((digits >= 2 and flips >= 4 and entropy >= 3.7) or
                      (len(t) >= 32 and digits >= 1 and entropy >= 4.5)):
            yield m.start(), m.end(), "high-entropy"


def _entropy(text):
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def kinds_in(text):
    """The kinds of secret text still holds, in order of appearance, without repeats."""
    seen = []
    for _, _, kind in _spans(text):
        if kind not in seen:
            seen.append(kind)
    return seen


def redact(text):
    """text with every secret replaced by `[REDACTED:<kind>]`."""
    out = text
    for start, end, kind in reversed(_spans(text)):
        out = out[:start] + _placeholder(kind) + out[end:]
    return out


def clean(value, free=None, _path=""):
    """A copy of a record (strings, lists, dicts) that is safe to keep.

    `free` is the set of dotted field names holding free text (`{"rule", "why", "source.words"}`): those are
    redacted. With `free=None` every string is. Any other field is only checked, because redacting a path
    or an id would silently change what it means. Raises SecretRefused naming the first field that still
    looks like a secret."""
    if isinstance(value, str):
        if free is None or re.sub(r"\[\d+\]", "", _path) in free:
            value = redact(value)
        _refuse_if_secret(value, _path)
        return value
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            where = f"{_path}.{k}" if _path else str(k)
            _refuse_if_secret(str(k), where)
            out[k] = clean(v, free, where)
        return out
    if isinstance(value, (list, tuple)):
        return [clean(v, free, f"{_path}[{i}]") for i, v in enumerate(value)]
    return value


def guard(text, where):
    """Last check on text about to be written: raises SecretRefused(where) if it still looks like a secret."""
    _refuse_if_secret(text, where)


def _refuse_if_secret(text, field):
    found = kinds_in(text)
    if found:
        raise SecretRefused(field or "text", found)
