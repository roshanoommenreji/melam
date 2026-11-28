from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from melam.lanes import gh
from melam.lanes.model import GhError

VIEW = {
    "number": 12, "title": "WP-14: lanes", "body": "## Evidence\nAC1: ok",
    "headRefName": "wp/WP-14-x",
    "state": "OPEN", "isDraft": False, "url": "https://example.invalid/pr/12",
    "files": [{"path": "melam/lanes/a.py"}, {"path": "tests/lanes/t.py"}],
    "statusCheckRollup": [
        {"name": "lint", "conclusion": "SUCCESS", "status": "COMPLETED"},
        {"name": "types", "conclusion": "FAILURE", "status": "COMPLETED"},
        {"name": "tests", "conclusion": "", "status": "IN_PROGRESS"},
    ],
}


class Fake:
    def __init__(self, out: str = "", code: int = 0, err: str = "") -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.out, self.code, self.err = out, code, err

    def __call__(self, argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append((argv, kw))
        return subprocess.CompletedProcess(argv, self.code, self.out, self.err)


def test_no_shell_30s_limit_and_no_merge_call(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(json.dumps(VIEW))
    monkeypatch.setattr(gh.subprocess, "run", fake)

    info = gh.pr_info(12)
    assert (info.number, info.branch, info.files) == (
        12, "wp/WP-14-x", ("melam/lanes/a.py", "tests/lanes/t.py"))
    assert info.checks == {"lint": "success", "types": "failure", "tests": "pending"}

    fake.out = json.dumps([VIEW])
    assert [p.number for p in gh.open_prs()] == [12]

    fake.out = ""
    gh.post_comment(12, "## card\nbody")

    assert len(fake.calls) == 3
    for argv, kw in fake.calls:
        assert isinstance(argv, list) and argv[0] == "gh"
        assert kw.get("shell", False) is False
        assert kw["timeout"] == 30
        assert not any("merge" in a or a == "push" for a in argv)
    assert fake.calls[0][0][:4] == ["gh", "pr", "view", "12"]
    assert fake.calls[1][0][:3] == ["gh", "pr", "list"]
    post_argv, post_kw = fake.calls[2]
    assert post_argv[:4] == ["gh", "pr", "comment", "12"] and "--body-file" in post_argv
    assert post_kw["input"] == "## card\nbody"


def test_failures_become_gh_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    login = "To get started with GitHub CLI, run: gh auth login"
    monkeypatch.setattr(gh.subprocess, "run", Fake("", 1, login))
    with pytest.raises(GhError, match="gh auth login"):
        gh.pr_info(1)

    monkeypatch.setattr(gh.subprocess, "run", Fake("not json"))
    with pytest.raises(GhError, match="unreadable"):
        gh.pr_info(1)

    def boom(argv: list[str], **kw: Any) -> None:
        raise subprocess.TimeoutExpired(argv, 30)

    monkeypatch.setattr(gh.subprocess, "run", boom)
    with pytest.raises(GhError, match="30"):
        gh.open_prs()

    def missing(argv: list[str], **kw: Any) -> None:
        raise FileNotFoundError("gh")

    monkeypatch.setattr(gh.subprocess, "run", missing)
    with pytest.raises(GhError, match="not installed"):
        gh.pr_info(1)


def test_available_reflects_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gh.shutil, "which", lambda name: None)
    assert gh.available() is False
    monkeypatch.setattr(gh.shutil, "which", lambda name: "/usr/bin/gh")
    assert gh.available() is True
