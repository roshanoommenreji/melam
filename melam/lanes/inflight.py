"""In-flight check (pilot finding 5): refuse a lane when the same ticket or WP is already built.

Reads the target repo's branches with git only, and open PRs with `gh` when it is installed.
A missing, offline or logged-out `gh` is skipped quietly. Nothing here prints or passes a token.
Call `check()` before a lane brief is made; it raises one plain line (exit 1 refused, 2 usage).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

TIMEOUT = 30


class InFlightError(Exception):
    """One plain line; `code` is the exit code (1 refused, 2 environment)."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def _pattern(ident: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(ident)}(?![0-9])", re.IGNORECASE)


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT,
        check=False, shell=False,
    )


def _branches(repo: Path) -> list[str]:
    try:
        done = _run(["git", "-C", str(repo), "for-each-ref", "--format=%(refname:short)",
                     "refs/heads", "refs/remotes"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InFlightError("git is not usable here; install git", 2) from exc
    if done.returncode != 0:
        raise InFlightError(f"{repo} is not a git repository; cannot check in-flight work", 2)
    return [b for b in done.stdout.splitlines() if b and not b.endswith("/HEAD")]


def _prs(repo: Path) -> list[dict[str, object]]:
    if shutil.which("gh") is None:
        return []
    try:
        done = _run(["gh", "pr", "list", "--state", "open", "--limit", "100",
                     "--json", "number,title,headRefName"])
        data = json.loads(done.stdout) if done.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    return [p for p in data if isinstance(p, dict)] if isinstance(data, list) else []


def check(repo: Path, ids: Iterable[str], own_branch: str = "") -> None:
    """Raise InFlightError when a branch or open PR already mentions one of `ids`."""
    wanted = [(i, _pattern(i)) for i in ids if i]
    own = own_branch.lower()
    for name in _branches(repo):
        bare = name.split("/", 1)[1] if name.startswith("origin/") else name
        if own and bare.lower() == own:
            continue
        for ident, pat in wanted:
            if pat.search(name):
                raise InFlightError(
                    f"{ident} is already in flight on branch {name}; "
                    "talk to the owner before assigning a lane"
                )
    for pr in _prs(repo):
        head = str(pr.get("headRefName", ""))
        if own and head.lower() == own:
            continue
        for ident, pat in wanted:
            if pat.search(head) or pat.search(str(pr.get("title", ""))):
                raise InFlightError(
                    f"{ident} is already in flight in PR #{pr.get('number')} ({head}); "
                    "talk to the owner before assigning a lane"
                )
