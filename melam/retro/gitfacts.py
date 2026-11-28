"""Read-only git facts for the retro metrics. Every failure is a GitError subclass."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

LOCK_PATH = "blueprint/BASELINE.lock"
TIMEOUT = 30.0
_REC = "\x01"
_SEP = "\x1f"
_FORMAT = "--format=%x01%H%x1f%P%x1f%aI%x1f%s"  # the same two separators, as git escapes them


class GitError(Exception):
    """git failed for a reason the report should show (exit 1)."""


class GitMissing(GitError):
    """git is not installed or timed out (exit 2)."""


class NotARepo(GitError):
    """The folder is not a git repository (exit 2)."""


@dataclass(frozen=True)
class Commit:
    sha: str
    parents: tuple[str, ...]
    date: str
    subject: str
    files: tuple[str, ...]


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    try:
        p = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), *args],
            capture_output=True, timeout=TIMEOUT, env=env, stdin=subprocess.DEVNULL, check=False,
        )
    except FileNotFoundError as e:
        raise GitMissing("git is not installed") from e
    except (subprocess.TimeoutExpired, OSError) as e:
        raise GitMissing(f"git did not respond ({e.__class__.__name__})") from e
    if check and p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace").strip().splitlines()
        first = err[0] if err else f"exit {p.returncode}"
        if "not a git repository" in first:
            raise NotARepo(first)
        raise GitError(first)
    return p


def _out(p: subprocess.CompletedProcess[bytes]) -> str:
    return p.stdout.decode("utf-8", "replace")


def check_repo(root: Path) -> None:
    """Raise NotARepo (or GitMissing) unless `root` is inside a git repository."""
    _git(root, "rev-parse", "--git-dir")


def has_commits(root: Path) -> bool:
    return _git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0


def main_ref(root: Path) -> str:
    """origin/main if it exists, else main, else HEAD."""
    for ref in ("origin/main", "main"):
        probe = _git(root, "rev-parse", "--verify", "-q", ref + "^{commit}", check=False)
        if probe.returncode == 0:
            return ref
    return "HEAD"


def first_lock_commit(root: Path, ref: str | None = None) -> str | None:
    """The commit that first added blueprint/BASELINE.lock: where Construction starts."""
    if not has_commits(root):
        return None
    ref = ref or main_ref(root)
    p = _git(root, "log", "--diff-filter=A", "--reverse", "--format=%H", ref, "--", LOCK_PATH)
    lines = _out(p).split()
    return lines[0] if lines else None


def _parse_log(text: str) -> list[Commit]:
    out: list[Commit] = []
    for rec in text.split(_REC):
        if not rec.strip():
            continue
        head, _, tail = rec.partition("\n")
        sha, parents, date, subject = (head.split(_SEP) + ["", "", "", ""])[:4]
        files = tuple(ln for ln in tail.splitlines() if ln.strip())
        out.append(Commit(sha, tuple(parents.split()), date, subject, files))
    return out


def commits_since(root: Path, since_sha: str | None, ref: str | None = None) -> list[Commit]:
    """Non-merge commits after `since_sha` (all of them when None), newest first, with files."""
    if not has_commits(root):
        return []
    ref = ref or main_ref(root)
    rng = f"{since_sha}..{ref}" if since_sha else ref
    return _parse_log(_out(_git(root, "log", "--no-merges", "--name-only", _FORMAT, rng)))


def _changed(root: Path, c: Commit) -> tuple[str, ...]:
    """Files added or modified by `c` against its first parent."""
    if c.parents:
        p = _git(root, "diff", "--name-only", "--diff-filter=AM", "-z", c.parents[0], c.sha)
    else:
        p = _git(root, "diff-tree", "--root", "-r", "--name-only", "--no-commit-id", "-z", c.sha)
    return tuple(n.decode("utf-8", "replace") for n in p.stdout.split(b"\0") if n)


def lock_history(root: Path, ref: str | None = None) -> list[Commit]:
    """Commits on main's first-parent line that changed BASELINE.lock, oldest first.

    `files` holds what each commit added or changed against its first parent, so a merge commit
    shows the whole merged branch.
    """
    if not has_commits(root):
        return []
    ref = ref or main_ref(root)
    log = _out(_git(root, "log", "--first-parent", "--reverse", _FORMAT, ref, "--", LOCK_PATH))
    return [
        Commit(c.sha, c.parents, c.date, c.subject, _changed(root, c)) for c in _parse_log(log)
    ]


def file_at_head(root: Path, path: str) -> str | None:
    """Text of `path` at HEAD, CRLF folded to LF; None when it is not tracked there."""
    if not has_commits(root):
        return None
    p = _git(root, "show", f"HEAD:{path}", check=False)
    return _out(p).replace("\r\n", "\n") if p.returncode == 0 else None


def generated_header_files(root: Path) -> list[str]:
    """Tracked files at HEAD whose first line starts with `<!-- generated by melam`."""
    if not has_commits(root):
        return []
    p = _git(root, "grep", "-l", "-F", "<!-- generated by melam", "HEAD", "--", check=False)
    found: list[str] = []
    for line in _out(p).splitlines():
        name = line.split(":", 1)[1] if ":" in line else line
        text = file_at_head(root, name)
        if text is not None and text.startswith("<!-- generated by melam"):
            found.append(name)
    return sorted(found)
