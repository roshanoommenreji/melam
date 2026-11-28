"""The GitHub CLI, read and comment only. Argv lists, no shell, 30 s limit per call.

There is no call here that changes a PR's state or a branch: C05 only reads PRs and posts a card
as a comment. Roshan merges, and the guard blocks anything else.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from .model import GhError, PrInfo

TIMEOUT = 30
_FIELDS = "number,title,body,headRefName,files,statusCheckRollup,state,isDraft,url"
_LOGIN_HINT = "gh is not logged in; run gh auth login"


def available() -> bool:
    """True when a `gh` executable is on the PATH (login is checked by the first call)."""
    return shutil.which("gh") is not None


def _run(argv: list[str], stdin: str | None = None) -> str:
    try:
        done = subprocess.run(
            argv, input=stdin, capture_output=True, text=True, encoding="utf-8",
            timeout=TIMEOUT, check=False, shell=False,
        )
    except FileNotFoundError as exc:
        raise GhError("gh is not installed; install the GitHub CLI and run gh auth login") from exc
    except subprocess.TimeoutExpired as exc:
        raise GhError(f"gh took longer than {TIMEOUT} s; try again") from exc
    if done.returncode != 0:
        text = (done.stderr or "").strip()
        if "auth login" in text or "not logged" in text.lower():
            raise GhError(_LOGIN_HINT)
        first = text.splitlines()[0] if text else f"exit {done.returncode}"
        raise GhError(f"gh failed: {first}")
    return done.stdout


def _check_value(item: dict[str, Any]) -> tuple[str, str] | None:
    name = item.get("name") or item.get("context")
    if not isinstance(name, str):
        return None
    done = str(item.get("conclusion") or item.get("state") or "").lower()
    return name, done if done else "pending"


def _info(raw: Any) -> PrInfo:
    if not isinstance(raw, dict):
        raise GhError("gh answered something unreadable (expected one PR)")
    try:
        checks: dict[str, str] = {}
        for item in raw.get("statusCheckRollup") or []:
            pair = _check_value(item)
            if pair:
                checks[pair[0]] = pair[1]
        return PrInfo(
            number=int(raw["number"]), title=str(raw.get("title", "")),
            body=str(raw.get("body") or ""), branch=str(raw["headRefName"]),
            files=tuple(str(f["path"]) for f in raw.get("files") or []),
            checks=checks, url=str(raw.get("url", "")), state=str(raw.get("state", "OPEN")),
            draft=bool(raw.get("isDraft", False)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GhError("gh answered something unreadable (a PR field is missing)") from exc


def _parse(out: str) -> Any:
    try:
        return json.loads(out)
    except ValueError as exc:
        raise GhError("gh answered something unreadable (not JSON)") from exc


def pr_info(n: int) -> PrInfo:
    return _info(_parse(_run(["gh", "pr", "view", str(n), "--json", _FIELDS])))


def open_prs() -> list[PrInfo]:
    data = _parse(_run(["gh", "pr", "list", "--state", "open", "--limit", "100",
                        "--json", _FIELDS]))
    if not isinstance(data, list):
        raise GhError("gh answered something unreadable (expected a list of PRs)")
    return [_info(item) for item in data]


def post_comment(n: int, body: str) -> None:
    """Add `body` to PR #n as a comment (read from stdin, so no quoting or length limit)."""
    _run(["gh", "pr", "comment", str(n), "--body-file", "-"], stdin=body)
