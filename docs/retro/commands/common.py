"""Shared helpers for the Kaval retro scripts. Read-only: git log/show/ls-files only."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

# Owner's local time. Override with RETRO_TZ_HOURS (e.g. 5.5). Git stores some commits in UTC.
TZ = timezone(timedelta(hours=float(os.environ.get("RETRO_TZ_HOURS", "5.5"))))


def repo_arg() -> str:
    """Kaval repo path from argv[1] or $KAVAL_REPO."""
    path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KAVAL_REPO", "")
    if not path:
        sys.exit("usage: <script> <kaval-repo-path>   (or set KAVAL_REPO)")
    return path


def git(repo: str, *args: str) -> str:
    """Run a read-only git command in repo and return stdout."""
    out = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return out.stdout


def commit_times(repo: str, merges: bool | None = None) -> list[datetime]:
    """Author timestamps (converted to TZ), oldest first. merges: None=all, True/False=filter."""
    args = ["log", "--reverse", "--format=%aI"]
    if merges is True:
        args.append("--merges")
    elif merges is False:
        args.append("--no-merges")
    lines = git(repo, *args).split()
    return sorted(datetime.fromisoformat(s).astimezone(TZ) for s in lines)
