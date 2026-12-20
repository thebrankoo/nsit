"""The store: everything the plugin keeps, all inside the project under `.claude/nsit/`.

    lessons/<id>-<slug>.md   one file per active or stale lesson (committed; see stale.py)
    lessons/archive/         lessons that ended, with the reason (committed; never shown to Claude, see ending.py)
    log.jsonl                append-only change history (committed; union-merged by git, see .gitattributes)
    drafts/D-<n>.md          remarks flagged as lessons but never recorded (gitignored, see drafts.py)
    failures.json            the latest failed commands, kept across sessions (gitignored, see failures.py)
    remarks.json             the person's words from the last turns Claude skipped (gitignored, see remarks.py)
    lifts.json               the gate or block lessons Claude was refused ending or changing (gitignored, see lifts.py)
    learned.json             the files Claude edited while a task lesson applied, so it comes up on them later
                             (gitignored, see learned.py)
    .state/                  scratch, gitignored: the messages that were not typed, without their text
                             (skipped.jsonl), the locks, and one folder per session:
    .state/<session>/        that session's current turn (turn.json), the judge's verdicts (judge-*.json),
                             which lessons each agent was shown, by id and a fingerprint of what it was
                             told (shown.json, shown.lock), the hashes of its scheduled prompts (crons.json)
                             and the instruction lines already reported. Two
                             sessions open in one project each keep their own. A session start clears its own
                             folder (compaction keeps the turn, verdicts and crons), a session end deletes it,
                             and a folder left untouched for a day is swept at the next session start.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import lesson as lessonfmt
from . import redact

STORE_DIR = Path(".claude") / "nsit"
CRONS = "crons.json"
NO_SESSION = "no-session"  # the folder of a hook payload without a session id
SKIPS_KEEP = 200  # the newest lines of .state/skipped.jsonl kept: every session adds to it
SESSION_IDLE = 24 * 3600  # seconds: a session folder untouched this long belongs to a session that is gone
# A start that sweeps an idle session first renames its folder to <folder>.sweeping-<seconds>-<pid> (one step that
# can't half-happen: only one start wins). A claim older than this was left by a crash and may be taken over.
SWEEP_CLAIM = re.compile(r"^(?P<folder>[^.]+)\.sweeping-(?P<at>\d+)-\d+$")
SWEEP_CLAIM_STALE = 300  # seconds: far past the 10 s a hook may run
# What .state/ held at its top before it had one folder per session (#40): swept at session start.
LEGACY_STATE = ("turn.json", "shown.json", "shown.lock", "stale-reported.json")
LEGACY_PREFIXES = ("judge-", "crons-")
GITIGNORE = [".state/", "drafts/", "failures.json", "failures.lock", "remarks.json", "remarks.lock", "lifts.json",
             "lifts.lock", "learned.json", "learned.lock"]
GITATTRIBUTES = ["log.jsonl merge=union"]


def now():
    """Current UTC time as ISO 8601 with Z. NSIT_NOW sets the clock (tests, reproducible runs)."""
    fixed = os.environ.get("NSIT_NOW")
    if fixed:
        return fixed
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def root_for_hook(payload):
    """The project a hook runs for, or None if it can't be found."""
    for cand in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        if cand and Path(cand).is_dir():
            return Path(cand)
    return None


def root_for_cli(cwd=None):
    """The project the CLI runs in: CLAUDE_PROJECT_DIR, else the nearest folder up holding a store,
    else the git top level, else the current folder."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    here = Path(cwd or os.getcwd()).resolve()
    for d in (here, *here.parents):
        if (d / STORE_DIR).is_dir():
            return d
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=here, capture_output=True,
                             text=True, timeout=5)
        if top.returncode == 0 and top.stdout.strip():
            return Path(top.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return here


def session_folder(session_id):
    """The name of a session's folder in .state/: its id made safe to use as a file name."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)[:80] if isinstance(session_id, str) else ""
    return name or NO_SESSION


def _fingerprint(fm):
    """What an agent is told about a lesson, as a short hash: its rule, mode and scope. The "shown" record keeps
    it beside the id, so a lesson changed since it was shown is shown again."""
    told = json.dumps([fm.get("rule"), fm.get("mode"), fm.get("scope")], sort_keys=True, default=str)
    return hashlib.sha256(told.encode("utf-8")).hexdigest()[:16]


class Store:
    def __init__(self, root, session=None):
        """`session` is the id of the session whose scratch this store reads and writes (session_dir). The
        lessons, log, drafts and the rest are the project's, shared by every session."""
        self.root = Path(root)
        self.dir = self.root / STORE_DIR
        self.lessons_dir = self.dir / "lessons"
        self.archive_dir = self.lessons_dir / "archive"
        self.state_dir = self.dir / ".state"
        self.session_dir = self.state_dir / session_folder(session)
        self.log_file = self.dir / "log.jsonl"

    def for_session(self, session):
        """The same project, seen from another session."""
        return Store(self.root, session)

    def legacy(self):
        """The same project, seen as the one session .state/ held before it had a folder per session (#40): its
        turn and verdicts are at the top of .state/. Only for keeping that turn's remark before it is swept."""
        old = Store(self.root)
        old.session_dir = self.state_dir
        return old

    def legacy_files(self):
        """The files the layout before #40 left at the top of .state/."""
        return [f for f in self.state_dir.iterdir() if f.name in LEGACY_STATE
                or (f.name.startswith(LEGACY_PREFIXES) and f.suffix == ".json")] if self.state_dir.is_dir() else []

    def _session_dirs(self):
        """The session folders in .state/. (The store holds no symlink here: hooks and the CLI check that first.)"""
        return [d for d in self.state_dir.iterdir() if d.is_dir() and not SWEEP_CLAIM.match(d.name)] \
            if self.state_dir.is_dir() else []

    def newest_session(self):
        """The id (folder name) of the session whose turn was saved last, or None. For the CLI run where the
        session is not known (NSIT_SESSION unset: the person's own terminal)."""
        turns = []
        for d in self._session_dirs():
            try:
                turns.append((os.lstat(d / "turn.json").st_mtime, d.name))
            except OSError:
                continue
        return max(turns)[1] if turns else None

    def idle_sessions(self, idle=SESSION_IDLE):
        """The ids (folder names) of the other sessions whose folder nothing has touched for `idle` seconds."""
        out = []
        for d in self._session_dirs():
            if d == self.session_dir:
                continue
            try:
                touched = max([os.lstat(d).st_mtime] + [os.lstat(f).st_mtime for f in d.iterdir()])
            except OSError:
                continue
            if time.time() - touched >= idle:
                out.append(d.name)
        return out

    def claim_idle_sessions(self, idle=SESSION_IDLE):
        """Claim the folders of the other sessions that nothing has touched for `idle` seconds, and the claims
        an earlier sweep left half-done (older than SWEEP_CLAIM_STALE). A claim renames the folder in one step,
        so when several starts go for the same session one wins and the others get nothing for it. Returns one
        Store per claimed folder (its session_dir is the claimed folder), for the caller to keep the remark of
        and delete."""
        wanted = [self.state_dir / name for name in self.idle_sessions(idle)]
        if self.state_dir.is_dir():
            now = time.time()
            wanted += [d for d in self.state_dir.iterdir() if d.is_dir() and (m := SWEEP_CLAIM.match(d.name))
                       and now - int(m["at"]) >= SWEEP_CLAIM_STALE]
        claimed = []
        for folder in wanted:
            base = SWEEP_CLAIM.sub(r"\g<folder>", folder.name)
            target = self.state_dir / f"{base}.sweeping-{int(time.time())}-{os.getpid()}"
            try:
                os.rename(folder, target)
            except OSError:  # another start claimed it first, or it is gone
                continue
            other = Store(self.root)
            other.session_dir = target
            claimed.append(other)
        return claimed

    def symlinks(self):
        """The symlinks at `.claude`, `.claude/nsit` or anywhere inside the store, as paths relative to the project,
        without following any (ADR 0011). Empty means the store is safe to use. Only the parts below the project
        root are looked at: the project itself may be reached through a link."""
        for part in (self.root / ".claude", self.dir):
            if part.is_symlink():
                return [part.relative_to(self.root).as_posix()]
        if not self.dir.is_dir():
            return []
        found = []
        for dirpath, dirnames, filenames in os.walk(self.dir):  # os.walk never follows links by default
            for name in dirnames + filenames:
                p = Path(dirpath) / name
                if p.is_symlink():
                    found.append(p.relative_to(self.root).as_posix())
        return sorted(found)

    # --- setup and session state ----------------------------------------------------------------

    def ensure(self):
        self.lessons_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        gi = self.dir / ".gitignore"
        have = gi.read_text().split() if gi.exists() else []
        missing = [line for line in GITIGNORE if line not in have]
        if missing:
            gi.write_text("".join(f"{line}\n" for line in have + missing))
        # Two branches that both appended to the log merge without a conflict: git keeps both sides' lines.
        ga = self.dir / ".gitattributes"
        lines = ga.read_text().splitlines() if ga.exists() else []
        missing = [line for line in GITATTRIBUTES if line not in (l.strip() for l in lines)]
        if missing:
            ga.write_text("".join(f"{line}\n" for line in lines + missing))

    def ensure_session(self):
        self.ensure()
        self.session_dir.mkdir(exist_ok=True)

    def empty_session(self, keep=()):
        """Empty this session's folder, but for the files named in `keep`. Other sessions' folders stay."""
        if self.session_dir.is_dir():
            for f in self.session_dir.iterdir():
                if f.name in keep:
                    continue
                if f.is_dir():
                    shutil.rmtree(f, ignore_errors=True)
                else:
                    f.unlink(missing_ok=True)

    def delete_session(self):
        """Delete this session's folder."""
        shutil.rmtree(self.session_dir, ignore_errors=True)

    def write_turn(self, turn):
        self.ensure_session()
        text = json.dumps(redact.clean(turn))
        redact.guard(text, ".state/turn.json")
        _write_atomic(self.session_dir / "turn.json", text)

    def read_turn(self):
        try:
            return json.loads((self.session_dir / "turn.json").read_text())
        except (OSError, ValueError):
            return None

    def update_turn(self, **changes):
        """Change fields of the current turn (what a hook or the CLI learned since it was saved)."""
        turn = self.read_turn()
        if turn is not None:
            self.write_turn({**turn, **changes})

    def mark_recorded(self, how):
        """The turn was dealt with: `how` is "add" or "skip" ("update" joins them with its ticket). Stop then does not send Claude back."""
        self.update_turn(recorded=how)

    def write_crons(self, crons):
        """Keep the fingerprints of this session's scheduled prompts (origin.scheduled_prompts), replacing its
        list. Hashes only: the prompts themselves are never kept. Not passed through redact.guard: a SHA-256 in
        hex looks like a token to it, and the file holds nothing else."""
        self.ensure_session()
        _write_atomic(self.session_dir / CRONS, json.dumps(crons))

    def read_crons(self):
        """The fingerprints kept for this session's scheduled prompts, or None."""
        try:
            crons = json.loads((self.session_dir / CRONS).read_text())
        except (OSError, ValueError):
            return None
        return crons if isinstance(crons, dict) else None

    def record_skip(self, session_id, prompt_id, kind, signal):
        """Note that a message was not typed (origin.classify) and so taught nothing: when, in which session, which
        prompt, what kind and which signal decided. Never the message text. The record is shared by every session
        and keeps the newest SKIPS_KEEP lines. A line that can't be written is lost quietly: the record is for the
        person looking, nothing depends on it."""
        entry = {"time": now(), "session_id": _id_or_none(session_id), "prompt_id": _id_or_none(prompt_id),
                 "kind": kind, "signal": signal}
        line = json.dumps(entry)
        try:
            redact.guard(line, ".state/skipped.jsonl")
            self.ensure()
            f = self.state_dir / "skipped.jsonl"
            with _locked(self.state_dir / "skipped.lock"):  # another session may append while this one trims
                with open(f, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
                lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
                if len(lines) > SKIPS_KEEP:
                    _write_atomic(f, "".join(lines[-SKIPS_KEEP:]))
        except (OSError, redact.SecretRefused):
            pass

    def show_once(self, agent, ranked, limit):
        """From the lessons that apply, ranked, take up to `limit` that `agent` has not been shown yet, record
        them as shown, and return them cleaned of secrets. `agent` is the subagent's id, or None for the main
        agent: a subagent starts with an empty context, so it is told again what the main agent was told.
        The record is the session's shown.json and is gone after any start of that session (compaction
        included), so lessons come back once their text has left the context. It keeps each lesson's id with a
        fingerprint of what the agent was told (rule, mode, scope): a lesson another session changed since counts
        as not shown yet, and is shown once more. Hooks of parallel tool calls run at the same time: the record
        is read and written under a lock, so one lesson is shown once."""
        if not ranked:
            return []
        out = []
        with self._shown(agent) as seen:
            for path, fm in ranked:
                if len(out) >= limit:
                    break
                prints = _fingerprint(fm)
                if seen.get(fm.get("id")) == prints:
                    continue
                seen[fm.get("id")] = prints  # a lesson that can't be made safe is not retried either
                try:
                    out.append(self.scrub(path, fm))
                except redact.SecretRefused:
                    continue
        return out

    def mark_shown(self, agent, lessons):
        """Record that `agent` was told `lessons` (frontmatters) by some other means: the always-on digest at
        session start. A later show_once leaves them out until they change."""
        if lessons:
            with self._shown(agent) as seen:
                seen.update({fm.get("id"): _fingerprint(fm) for fm in lessons})

    @contextmanager
    def _shown(self, agent):
        """Under the session's shown lock: the {lesson id: fingerprint} that `agent` was shown, for the caller
        to read and change in place. What it leaves is written back."""
        self.ensure_session()
        key = agent or "main"
        with _locked(self.session_dir / "shown.lock"):
            try:
                record = json.loads((self.session_dir / "shown.json").read_text())
            except (OSError, ValueError):
                record = {}
            if not isinstance(record, dict):
                record = {}
            before = record.get(key) if isinstance(record.get(key), dict) else {}  # an older list of ids counts as empty
            seen = dict(before)
            yield seen
            if seen != before:
                record[key] = seen
                _write_atomic(self.session_dir / "shown.json", json.dumps(record))

    # --- lessons --------------------------------------------------------------------------------

    def _read_lessons(self):
        """[(path, frontmatter, problems)] for every lesson file in lessons/ (not the archive). `problems` is
        [(key, lessonfmt.UNREADABLE | lessonfmt.MISSING)]: empty for a lesson that reads fine. A file with no
        frontmatter, or without an id line and not named like a lesson (L-0001-...), is not a lesson: skipped."""
        out = []
        if not self.lessons_dir.is_dir():
            return out
        for f in sorted(self.lessons_dir.glob("*.md")):
            try:
                fm, bad = lessonfmt.read(f.read_text())
            except (OSError, ValueError):
                continue
            problems = [(k, lessonfmt.UNREADABLE) for k in bad]
            if not fm.get("id") and "id" not in bad:
                if not re.match(r"L-\d+-", f.name):
                    continue
                problems = [("id", lessonfmt.MISSING)]  # the rest says more once the id is back
            else:
                problems += [(k, lessonfmt.MISSING) for k in lessonfmt.missing(fm) if k not in bad]
            out.append((f, fm, problems))
        return out

    def lessons(self):
        """Every lesson in lessons/ (not the archive), parsed. A lesson with a line the plugin can't read, or one
        that is missing, is not here: it is held back, see `unreadable`. Every caller therefore leaves it alone,
        and never rewrites it."""
        return [(f, fm) for f, fm, problems in self._read_lessons() if not problems]

    def archived(self):
        """[(path, frontmatter)] for every file in lessons/archive/ (ended or superseded lessons), newest first by
        the time it ended. Only `nsit list` reads them: archived lessons are never shown to Claude as lessons. A
        file that can't be read, or has no id, comes last with None for its frontmatter, so it is still counted."""
        read, unread = [], []
        for f in sorted(self.archive_dir.glob("*.md")) if self.archive_dir.is_dir() else []:
            try:
                fm, _ = lessonfmt.read(f.read_text())
            except (OSError, ValueError):
                fm = None
            (read if fm and fm.get("id") else unread).append((f, fm if fm and fm.get("id") else None))
        read.sort(key=lambda item: (lessonfmt.ended_time(item[1]), str(item[1]["id"])), reverse=True)
        return read + unread

    def unreadable(self):
        """[(path, name, problems)] of the lessons held back because a line can't be read or is missing (the
        glossary's Unreadable): the file, the lesson's id (or its file name when the id line is the problem), and
        the problems as [(key, lessonfmt.UNREADABLE | lessonfmt.MISSING)]. Such a file is never written to; it
        applies again by itself once the line is fixed."""
        return [(f, fm.get("id") or f.name, problems) for f, fm, problems in self._read_lessons() if problems]

    @contextmanager
    def locked(self):
        """The lessons lock: held while lessons are changed in place, since hooks of parallel tool calls run at
        the same time."""
        self.ensure()
        with _locked(self.state_dir / "lessons.lock"):
            yield

    def active_lesson(self, lesson_id):
        """(path, lesson) of the active lesson with this id, or None."""
        return next(((p, fm) for p, fm in self.lessons() if fm.get("id") == lesson_id and fm.get("status") == "active"), None)

    def next_id(self):
        top = 0
        for f in self.dir.rglob("L-*.md") if self.dir.is_dir() else []:
            m = re.match(r"L-(\d+)", f.name)
            if m:
                top = max(top, int(m.group(1)))
        return f"L-{top + 1:04d}"

    def today(self):
        """The current day, UTC, as YYYY-MM-DD (the clock is `now`)."""
        return now()[:10]

    def _fresh(self, path, fm):
        """The lesson in `path` as it is now, read again by its id, or None if it is gone, can't be read, or the
        file now holds another lesson. Called under the lessons lock: what a caller read earlier may be out of
        date by the time it holds the lock, and a lesson ended in between must stay ended."""
        try:
            cur, bad = lessonfmt.read(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if bad or lessonfmt.missing(cur) or cur.get("id") != fm.get("id"):
            return None
        return cur

    def end_lesson(self, path, fm, reason, how):
        """Move a lesson to the archive, marked ended with the reason and who ended it ("condition": the plugin
        saw it met; "claude" or "person": `nsit end`, run by Claude or in the person's own terminal). The reason
        is redacted. Done under the lessons lock, on the lesson as it is by then (a violation counted meanwhile
        is kept). Returns the archived lesson, or None if it was already gone or ended (another session did it
        first): nothing is written or logged then. Raises redact.SecretRefused, or OSError if it can't be moved,
        leaving the lesson."""
        with self.locked():
            cur = self._fresh(path, fm)
            if cur is None or cur.get("status") not in ("active", "stale"):
                return None
            ended = {**cur, "status": "ended", "ended": {"reason": " ".join(reason.split()), "by": how, "time": now()}}
            self.archive_dir.mkdir(parents=True, exist_ok=True)
            dest, ended = self.write_lesson(ended, self.archive_dir / path.name)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                dest.unlink(missing_ok=True)  # not moved: the lesson stays active, not in both places
                raise
            self.append_log({"action": "end", "id": fm["id"], "by": how, "reason": ended["ended"]["reason"]})
        return ended

    def supersede_lesson(self, path, fm, by):
        """Move a lesson that a newer lesson `by` (its id) replaced to the archive, linked to it, the way
        end_lesson moves an ended one: under the lessons lock, on the lesson as it is by then, so a change another
        session made meanwhile is kept. Returns the archived path, or None if it was already gone or ended. Raises
        redact.SecretRefused, leaving the lesson where it was."""
        with self.locked():
            cur = self._fresh(path, fm)
            if cur is None or cur.get("status") not in ("active", "stale"):
                return None
            done = {**cur, "status": "superseded", "superseded_by": by,
                    "ended": {"reason": f"superseded by {by}", "by": "supersede", "time": now()}}
            self.archive_dir.mkdir(parents=True, exist_ok=True)
            dest, done = self.write_lesson(done, self.archive_dir / path.name)
            path.unlink(missing_ok=True)
            self.append_log({"action": "supersede", "id": fm["id"], "by": by})
        return dest

    def write_lesson(self, fm, path=None):
        """Write a lesson file; the body is always generated from the frontmatter. Free text is redacted and
        anything else that looks like a secret refuses the write (redact.SecretRefused). Returns the path
        and the lesson as written."""
        self.ensure()
        fm = redact.clean(fm, free=lessonfmt.FREE_TEXT)
        path = path or self.lessons_dir / f"{fm['id']}-{_slug(fm['rule'])}.md"
        text = lessonfmt.dump(fm)
        redact.guard(text, path.name)
        _write_atomic(path, text, tmp_dir=self.state_dir)
        return path, fm

    def scrub(self, path, fm):
        """A lesson read from disk, made safe to show: secrets redacted in the file (and logged) and the
        cleaned frontmatter returned. Raises redact.SecretRefused if a field that can't be redacted holds one. A
        file that can't be written is left as it is (see log_skipped_write); the cleaned lesson is returned anyway.
        The file is rewritten under the lessons lock, from the lesson as it is by then; one that was ended or
        moved meanwhile is not written back."""
        cleaned = redact.clean(fm, free=lessonfmt.FREE_TEXT)
        if cleaned != fm:
            try:
                with self.locked():
                    cur = self._fresh(path, fm)
                    if cur is not None:
                        self.write_lesson(cur, path)  # cleaned again inside: the rewrite keeps other sessions' changes
                        self.append_log({"action": "redact", "id": fm.get("id")})
            except OSError as e:  # shown cleaned all the same; the file keeps the secret until it can be written
                self.log_skipped_write(fm.get("id"), "redact", e)
        return cleaned

    def rerender(self, path, fm):
        """Regenerate a lesson's body from its frontmatter if it drifted, and log that. True if rewritten. A file
        that can't be written is left as it is (see log_skipped_write): the lesson still applies as read. The
        rewrite is done under the lessons lock, from the lesson as it is by then; one that was ended or moved
        meanwhile, or already put right by another session, is left alone."""
        try:
            if path.read_text(encoding="utf-8") == lessonfmt.dump(fm):
                return False
            with self.locked():
                cur = self._fresh(path, fm)
                if cur is None or path.read_text(encoding="utf-8") == lessonfmt.dump(cur):
                    return False
                self.write_lesson(cur, path)
                self.append_log({"action": "render", "id": fm["id"]})
        except OSError as e:
            self.log_skipped_write(fm.get("id"), "render", e)
            return False
        except redact.SecretRefused:
            return False  # session start reports the lesson that can't be made safe
        return True

    def record_violation(self, lesson_id, how, what):
        """Count one violation of an active lesson. The count is kept on the lesson file; a lesson that is not in
        block mode and reaches ESCALATE_AFTER violations moves up to block (gate if the plugin can't check it),
        and that is logged. Read and written under a lock: hooks of parallel tool calls run at the same time.
        `how` is "edit", "command" or "correction", `what` the path, command or words. Returns
        (lesson now, mode before), or None if there is nothing to count (ended, gone, or unsafe to write). A file
        that can't be written is left as it is (see log_skipped_write): the lesson comes back as read, not moved up."""
        self.ensure()
        with _locked(self.state_dir / "lessons.lock"):
            found = next(((p, fm) for p, fm in self.lessons() if fm.get("id") == lesson_id), None)
            if found is None or found[1].get("status") != "active":
                return None
            path, fm = found
            before = fm.get("mode")
            count = (fm.get("violations") if isinstance(fm.get("violations"), int) else 0) + 1
            fm = {**fm, "violations": count}
            target = lessonfmt.hardest_mode(fm)
            if (before != "block" and count >= lessonfmt.ESCALATE_AFTER
                    and lessonfmt.MODE_ORDER.get(target, 2) < lessonfmt.mode_rank(fm)):
                fm["mode"] = target
            try:
                _, fm = self.write_lesson(fm, path)  # the lesson as kept: free text redacted
                seen = _clip(redact.redact(what), 120)  # redact before cutting, so a secret keeps its shape
            except redact.SecretRefused:
                return None
            except OSError as e:  # not counted and not moved up, but still reported: the lesson applies as read
                self.log_skipped_write(lesson_id, "violation", e)
                try:
                    return redact.clean({**found[1], "violations": count}, free=lessonfmt.FREE_TEXT), before
                except redact.SecretRefused:
                    return None
            self.append_log({"action": "violation", "id": lesson_id, "how": how, "what": seen,
                             "violations": count})
            if fm["mode"] != before:
                self.append_log({"action": "escalate", "id": lesson_id, "from": before, "to": fm["mode"],
                                 "violations": count})
        return fm, before

    def log_skipped_write(self, lesson_id, step, error):
        """Log that a write to one lesson failed (`step`: what the write was for) and was skipped. A hook leaves
        that lesson as it was and goes on with the others, so one file that can't be written hides nothing else.
        Best effort: a log that can't be written either is let go."""
        try:
            self.append_log({"action": "write-skipped", "id": lesson_id, "step": step,
                             "error": getattr(error, "strerror", None) or type(error).__name__})
        except (OSError, redact.SecretRefused):
            pass

    def append_log(self, entry):
        self.ensure()
        line = json.dumps(redact.clean({"time": now(), **entry}), ensure_ascii=False)
        redact.guard(line, "log.jsonl")
        with open(self.log_file, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


@contextmanager
def _locked(path):
    """An exclusive lock on `path` for the length of the block; no lock where the platform has none."""
    try:
        import fcntl
        fh = open(path, "a")
    except (ImportError, OSError):
        yield
        return
    with fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX)
        except OSError:
            pass
        yield


def _id_or_none(value):
    """An id from a hook payload, if it looks like one (a UUID or a short token), else None: the skip record
    holds nothing a payload could use to smuggle text in."""
    return value if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,80}", value) else None


def _clip(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _slug(text, n=6, max_len=48):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "-".join(words[:n])[:max_len].strip("-") or "lesson"


def _write_atomic(path, text, tmp_dir=None):
    """Write `text` to `path` so a reader sees the old file or the new one, never half of it. The temporary file
    has a name of its own (two writes of one file at once never share it) and sits in `tmp_dir`, or next to the
    file. A write that is killed before the move leaves the temporary file there, so a file in a committed
    folder passes `tmp_dir` as the gitignored `.state/`."""
    tmp = (tmp_dir or path.parent) / f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)  # best effort: no half-written file left behind
        raise
