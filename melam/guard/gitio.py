"""Thin git helpers (subprocess, always with a timeout). Every failure is a GitError."""

from __future__ import annotations

import os
import subprocess
import time

TIMEOUT = 5.0
_deadline: float | None = None


def set_deadline(seconds: float | None) -> None:
    """All later git calls share one monotonic deadline (the hook's 2 s budget). None = off."""
    global _deadline
    _deadline = None if seconds is None else time.monotonic() + seconds


class GitError(Exception):
    """git is missing, timed out, or failed unexpectedly."""


def run(args: list[str], cwd: str, timeout: float = TIMEOUT) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    if _deadline is not None:
        timeout = min(timeout, _deadline - time.monotonic())
        if timeout <= 0.05:
            raise GitError("deadline reached")
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            timeout=timeout,
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise GitError("git timed out") from e
    except OSError as e:
        raise GitError(f"git unavailable: {e.__class__.__name__}") from e


def _text(p: subprocess.CompletedProcess[bytes]) -> str:
    return p.stdout.decode("utf-8", "replace").strip()


def _names(p: subprocess.CompletedProcess[bytes]) -> list[str]:
    return [n.decode("utf-8", "replace") for n in p.stdout.split(b"\0") if n]


def toplevel(cwd: str) -> str | None:
    """Repo root with forward slashes, or None when cwd is not in a repo (or git refuses)."""
    p = run(["rev-parse", "--show-toplevel"], cwd)
    return _text(p) if p.returncode == 0 and p.stdout.strip() else None


def has_head(root: str) -> bool:
    """False in a repository that has no commit yet."""
    return run(["rev-parse", "--verify", "-q", "HEAD"], root).returncode == 0


def branch(root: str) -> str:
    """Current branch; '' when detached."""
    p = run(["symbolic-ref", "-q", "--short", "HEAD"], root)
    if p.returncode == 0:
        return _text(p)
    if p.returncode == 1:
        return ""
    raise GitError("cannot read the current branch")


def existing_refs(root: str) -> set[str]:
    """Which of origin/main and main exist, as full ref names."""
    p = run(
        ["for-each-ref", "--format=%(refname)", "refs/remotes/origin/main", "refs/heads/main"],
        root,
    )
    if p.returncode != 0:
        raise GitError("cannot list refs")
    return set(_text(p).split())


def ref_exists(root: str, ref: str) -> bool:
    return run(["rev-parse", "--verify", "-q", f"{ref}^{{commit}}"], root).returncode == 0


def read_at(root: str, ref: str, path: str) -> bytes | None:
    p = run(["show", f"{ref}:{path}"], root)
    return p.stdout if p.returncode == 0 else None


def staged_names(root: str) -> list[str]:
    p = run(["diff", "--cached", "--name-only", "-z", "--no-renames"], root)
    if p.returncode != 0:
        raise GitError("cannot list staged files")
    return _names(p)


def staged_content(root: str, path: str) -> bytes | None:
    p = run(["show", f":{path}"], root)
    return p.stdout if p.returncode == 0 else None


def tracked(root: str, pathspec: str) -> list[str]:
    p = run(["ls-files", "-z", "--", pathspec], root)
    return _names(p) if p.returncode == 0 else []


def diff_names(root: str, base: str) -> list[str]:
    """Files changed on this branch vs base: committed, uncommitted and untracked."""
    out: set[str] = set()
    p = run(["diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD"], root)
    if p.returncode != 0:
        p = run(["diff", "--name-only", "-z", "--no-renames", base, "HEAD"], root)
        if p.returncode != 0:
            raise GitError("cannot diff against the base")
    out.update(_names(p))
    for extra in (
        ["diff", "--name-only", "-z", "--no-renames", "HEAD"],
        ["ls-files", "--others", "--exclude-standard", "-z"],
    ):
        q = run(extra, root)
        if q.returncode == 0:
            out.update(_names(q))
    return sorted(out)


def last_commit_touching(root: str, ref: str, path: str) -> tuple[str, str, str, str] | None:
    """The commit on ref's own (first-parent) history that last changed path: for a merged PR,
    the merge commit, not the last commit inside the PR (ACR-001)."""
    p = run(
        ["log", "-1", "--first-parent", "--format=%h%x1f%an%x1f%aI%x1f%s", ref, "--", path], root
    )
    if p.returncode != 0 or not p.stdout.strip():
        return None
    parts = _text(p).split("\x1f")
    return (parts[0], parts[1], parts[2], parts[3]) if len(parts) == 4 else None
