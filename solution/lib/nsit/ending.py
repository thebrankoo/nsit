"""End conditions: when a lesson stops applying, and the check that ends it.

A lesson's `until` is one of five kinds (lesson.UNTIL_FIELD). The plugin checks four itself, at session start and
after a Bash command that moves the work (`git merge`, `pull`, `checkout`, `switch`):

    branch_merged   the branch is merged into the checked-out branch
    date            that day has come (UTC, clock set by NSIT_NOW)
    path_exists     the path now exists in the project
    path_missing    the path is gone from the project

The fifth, `text`, is shown with the lesson and ended by Claude with `nsit end` (see cli.py).
A met condition ends the lesson: store.end_lesson moves it to lessons/archive/ with the reason.
"""
import os
import re
import subprocess

from .lesson import Invalid, normal_date
from .redact import SecretRefused

# `git [options] merge|pull|checkout|switch`, also inside `cd x && git merge y`
GIT_MOVES = re.compile(r"\bgit\b(?:\s+-{1,2}[\w-]+(?:=\S+)?(?:\s+[^\s-]\S*)?)*\s+(?:merge|pull|checkout|switch)\b")
MERGES_LOOKED_AT = 2000
BASE_LENGTH = 12
NO_BRANCH_YET = "none"  # until.base of a branch that did not exist when the lesson was recorded


def moves_the_work(command):
    return bool(GIT_MOVES.search(command))


def check(store):
    """End every active lesson whose condition is met. Returns [(lesson, reason)] for what ended."""
    ended = []
    for path, fm in store.lessons():
        if fm.get("status") != "active":
            continue
        reason = met(store.root, fm.get("until"), store.today())
        if reason is None:
            continue
        try:
            done = store.end_lesson(path, fm, reason, "condition")
        except SecretRefused:
            continue  # session start reports the lesson that can't be made safe; it stays where it is
        if done:
            ended.append((fm, reason))
    return ended


def met(root, until, today):
    """Why the condition holds (one line), or None if it does not or cannot be checked."""
    if not isinstance(until, dict):
        return None
    kind = until.get("kind")
    if kind == "date":
        day = normal_date(str(until.get("date")))  # a lesson saved before dates were padded may hold 2026-12-5
        return f"the date {day} has come" if day and today >= day else None
    if kind in ("path_exists", "path_missing"):
        path = str(until.get("path"))
        there = os.path.lexists(os.path.join(root, path))
        if kind == "path_exists":
            return f"{path} now exists" if there else None
        return f"{path} is gone" if not there else None
    if kind == "branch_merged":
        return _branch_merged(root, until)
    return None  # text: only Claude can tell


def on_add(store, fm):
    """A new lesson's condition, made ready: a branch with no work of its own yet remembers where it stands (it is
    merged only once it has moved on and been merged). Raises Invalid if the condition already holds, since the
    lesson would end at once."""
    until = fm.get("until")
    if not isinstance(until, dict):
        return
    if until.get("kind") == "branch_merged":
        tip = _tip(store.root, until["branch"])
        if tip is None:
            until["base"] = NO_BRANCH_YET  # made later, it can't be told from a branch with no work: only a merge commit counts
        elif _is_ancestor(store.root, tip):
            until["base"] = tip[:BASE_LENGTH]  # short: a full hash would look like a secret
    reason = met(store.root, until, store.today())
    if reason:
        raise Invalid([f"this end condition already holds ({reason}), so the lesson would end at once. Name a "
                       f"condition that is still ahead, or leave out \"until\"."])


# --- branch_merged ----------------------------------------------------------------------------------------

def _git(root, *args):
    """Output of a git command in the project, or None if it fails."""
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _tip(root, branch):
    out = _git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}^{{commit}}")
    return out.strip() if out and out.strip() else None


def _is_ancestor(root, commit):
    try:
        done = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", commit, "HEAD"],
                              capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def _branch_merged(root, until):
    """The merge commit that brought the branch in (found by its second parent, else by its message, so a branch
    deleted after the merge still counts), or else a fast-forward: the branch has moved since the lesson was
    recorded and its tip is now part of the checked-out branch."""
    branch = until["branch"]
    tip = _tip(root, branch)
    log = _git(root, "log", "--merges", "-n", str(MERGES_LOOKED_AT), "--format=%H %P%x09%h%x09%s")
    for line in (log or "").splitlines():
        hashes, _, rest = line.partition("\t")
        short, _, subject = rest.partition("\t")
        if (tip and tip in hashes.split()[2:]) or _names_branch(subject, branch):
            return f"merged in {short}: {subject}"
    base = until.get("base")
    if tip and base != NO_BRANCH_YET and not (base and tip.startswith(base)) and _git(root, "symbolic-ref", "--short", "-q", "HEAD") != f"{branch}\n" \
            and _is_ancestor(root, tip):
        here = (_git(root, "rev-parse", "--short", "HEAD") or "").strip()
        return f"branch {branch} is part of the checked-out branch (fast-forward, now at {here})"
    return None


def _names_branch(subject, branch):
    b = re.escape(branch)
    return bool(re.search(rf"^Merge (?:remote-tracking )?branch '(?:(?:origin|upstream)/)?{b}'", subject)
                or re.search(rf"^Merge pull request #\d+ from [\w.-]+/{b}\s*$", subject))
