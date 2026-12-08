"""End conditions: when a lesson stops applying, and the check that ends it.

A lesson's `until` is one of five kinds (lesson.UNTIL_FIELD). The plugin checks four itself, at session start and
after a Bash command that moves the work (`git merge`, `pull`, `checkout`, `switch`):

    branch_merged   the branch is merged into the checked-out branch or into the main line (main, master, origin/HEAD)
    date            that day has come (UTC, clock set by NSIT_NOW)
    path_exists     the path now exists in the project
    path_missing    the path is gone from the project

The fifth, `text`, is shown with the lesson and ended with `nsit end` (see cli.py): by Claude for a remind lesson,
by the person for a gate or block one (ADR 0012).
A met condition ends the lesson: store.end_lesson moves it to lessons/archive/ with the reason.
"""
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from functools import cached_property

from .lesson import Invalid, normal_date
from .redact import SecretRefused

# `git [options] merge|pull|checkout|switch`, also inside `cd x && git merge y`
GIT_MOVES = re.compile(r"\bgit\b(?:\s+-{1,2}[\w-]+(?:=\S+)?(?:\s+[^\s-]\S*)?)*\s+(?:merge|pull|checkout|switch)\b")
MERGES_LOOKED_AT = 2000  # a cap on the merge log, besides its --since window
SINCE_SLACK = timedelta(days=30)
BASE_LENGTH = 12
NO_BRANCH_YET = "none"  # until.base of a branch that did not exist when the lesson was recorded


def moves_the_work(command):
    return bool(GIT_MOVES.search(command))


def check(store):
    """End every active lesson whose condition is met. Returns [(lesson, reason)] for what ended. The lessons share
    one read of the git state (GitState), so the cost does not grow with the number of branch_merged lessons."""
    ended = []
    active = [(path, fm) for path, fm in store.lessons() if fm.get("status") == "active"]
    git = GitState(store.root, [fm for _, fm in active])
    today = store.today()
    for path, fm in active:
        reason = met(store.root, fm, today, git)
        if reason is None:
            continue
        try:
            done = store.end_lesson(path, fm, reason, "condition")
        except SecretRefused:
            continue  # session start reports the lesson that can't be made safe; it stays where it is
        except OSError as e:
            store.log_skipped_write(fm.get("id"), "end", e)  # it stays active, as read, until it can be moved
            continue
        if done:
            ended.append((fm, reason))
    return ended


def met(root, fm, today, git):
    """Why the lesson's end condition holds (one line), or None if it does not or cannot be checked. `git` is the
    git state the lessons of one check share (one lesson's alone, from on_add)."""
    until = fm.get("until")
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
        return _branch_merged(until, git)
    return None  # text: only Claude can tell


def on_add(store, fm):
    """A new lesson's condition, made ready: a branch with no work of its own yet remembers where it stands (it is
    merged only once it has moved on and been merged). Raises Invalid if the condition already holds, since the
    lesson would end at once."""
    until = fm.get("until")
    if not isinstance(until, dict):
        return
    git = GitState(store.root, [fm])
    if until.get("kind") == "branch_merged":
        tip = git.tips.get(until["branch"])
        if tip is None:
            until["base"] = NO_BRANCH_YET  # made later, it can't be told from a branch with no work: only a merge commit counts
        elif git.is_ancestor(tip):
            until["base"] = tip[:BASE_LENGTH]  # short: a full hash would look like a secret
    reason = met(store.root, fm, store.today(), git)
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


class GitState:
    """The git state the branch_merged conditions of one check share. Each part is read the first time a lesson
    needs it and then kept, so a check with no branch_merged lesson runs no git command at all."""

    def __init__(self, root, lessons):
        self.root = root
        self.since = _since([fm for fm in lessons if _kind(fm) == "branch_merged"])

    @cached_property
    def merges(self):
        """[(parents after the first, short hash, subject)] of the merge commits of the checked-out branch and of the
        main line, newest first, each once."""
        window = [f"--since={self.since:%Y-%m-%d %H:%M:%S +0000}"] if self.since else []
        # HEAD and the main line in one log: git lists each commit once, so there are no duplicates
        revs = ["HEAD", self.main_line] if self.main_line else []
        log = _git(self.root, "log", "--merges", "-n", str(MERGES_LOOKED_AT), *window, "--format=%H %P%x09%h%x09%s",
                   *revs, "--")
        out = []
        for line in (log or "").splitlines():
            hashes, _, rest = line.partition("\t")
            short, _, subject = rest.partition("\t")
            out.append((hashes.split()[2:], short, subject))
        return out

    @cached_property
    def tips(self):
        """{branch name: full hash of its tip} for every local branch."""
        out = _git(self.root, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads")
        tips = {}
        for line in (out or "").splitlines():
            commit, _, ref = line.partition(" ")
            tips[ref.removeprefix("refs/heads/")] = commit
        return tips

    @cached_property
    def main_line(self):
        """The ref of the project's main line: local main or master, else what origin/HEAD points to, whichever
        exists first. None if there is none (no such branch, no origin), so the check then reads HEAD alone."""
        for name in ("main", "master"):
            if name in self.tips:
                return f"refs/heads/{name}"
        target = (_git(self.root, "symbolic-ref", "-q", "refs/remotes/origin/HEAD") or "").strip()
        if target and _git(self.root, "rev-parse", "--verify", "-q", f"{target}^{{commit}}") is not None:
            return target
        return None

    @cached_property
    def branch(self):
        """The checked-out branch, or None when HEAD is detached."""
        out = _git(self.root, "symbolic-ref", "--short", "-q", "HEAD")
        return out.strip() if out else None

    def part_of(self, commit):
        """(what it is part of, short hash of that tip) for the checked-out branch, else the main line; None if of
        neither. Per commit, not kept: it is fast."""
        for rev, name in (("HEAD", "the checked-out branch"), (self.main_line, "the main line")):
            if rev and _git(self.root, "merge-base", "--is-ancestor", commit, rev) is not None:
                return name, (_git(self.root, "rev-parse", "--short", rev) or "").strip()
        return None

    def is_ancestor(self, commit):
        """Whether the commit is part of the checked-out branch or of the main line."""
        return self.part_of(commit) is not None


def _kind(fm):
    until = fm.get("until")
    return until.get("kind") if isinstance(until, dict) else None


def _since(lessons):
    """Where the merge log can stop: SINCE_SLACK before the oldest of these lessons was recorded. The merge that
    ends a lesson comes after it (on_add refuses a condition that already holds); the slack covers a clock that is
    off and a merge committed elsewhere and pulled later."""
    times = [_recorded(fm) for fm in lessons]
    if not times or None in times:
        return None
    return min(times) - SINCE_SLACK


def _recorded(fm):
    """When the lesson was recorded (source.time, UTC), or None if missing or unreadable."""
    try:
        when = datetime.fromisoformat(re.sub(r"Z$", "+00:00", fm["source"]["time"]))  # Python < 3.11 can't read Z
    except (KeyError, TypeError, ValueError):
        return None
    return when.astimezone(timezone.utc) if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _branch_merged(until, git):
    """The merge commit that brought the branch in (found by its second parent, else by its message, so a branch
    deleted after the merge still counts), or else a fast-forward: the branch has moved since the lesson was
    recorded and its tip is now part of the checked-out branch or of the main line. Both histories are read, so a
    merge made in another worktree, or while another branch is checked out, counts."""
    branch = until["branch"]
    tip = git.tips.get(branch)
    for parents, short, subject in git.merges:
        if (tip and tip in parents) or _names_branch(subject, branch):
            return f"merged in {short}: {subject}"
    base = until.get("base")
    if tip and base != NO_BRANCH_YET and not (base and tip.startswith(base)) and git.branch != branch \
            and git.main_line != f"refs/heads/{branch}":
        part = git.part_of(tip)
        if part:
            return f"branch {branch} is part of {part[0]} (fast-forward, now at {part[1]})"
    return None


def _names_branch(subject, branch):
    b = re.escape(branch)
    return bool(re.search(rf"^Merge (?:remote-tracking )?branch '(?:(?:origin|upstream)/)?{b}'", subject)
                or re.search(rf"^Merge pull request #\d+ from [\w.-]+/{b}\s*$", subject))
