from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from melam.lanes import inflight


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@x.invalid",
         "commit", "-q", "--allow-empty", "-m", "init")
    return tmp_path


@pytest.fixture(autouse=True)
def no_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inflight.shutil, "which", lambda _name: None)


def test_thl35_owner_branch_blocks_lane(repo: Path) -> None:
    _git(repo, "branch", "feature/THL-35-owner-built")
    with pytest.raises(inflight.InFlightError) as err:
        inflight.check(repo, ["THL-35"])
    assert "THL-35" in err.value.message and "feature/THL-35-owner-built" in err.value.message
    assert "\n" not in err.value.message


def test_clear_when_no_match_and_no_prefix_false_positive(repo: Path) -> None:
    _git(repo, "branch", "feature/THL-350-other")
    inflight.check(repo, ["THL-35"])


def test_case_insensitive_and_wp_id(repo: Path) -> None:
    _git(repo, "branch", "wp/wp-24-inflight")
    with pytest.raises(inflight.InFlightError):
        inflight.check(repo, ["WP-24"])


def test_own_branch_is_ignored(repo: Path) -> None:
    _git(repo, "branch", "wp/WP-24-inflight")
    inflight.check(repo, ["WP-24"], own_branch="wp/WP-24-inflight")


def test_open_pr_found_via_gh_and_no_token_printed(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inflight.shutil, "which", lambda _name: "gh")
    seen: dict[str, Any] = {}
    real = subprocess.run

    def fake(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if argv[0] != "gh":
            return real(argv, **kw)
        seen["argv"] = argv
        out = '[{"number":9,"title":"THL-35 build","headRefName":"x","url":"u"}]'
        return subprocess.CompletedProcess(argv, 0, out, "")

    monkeypatch.setattr(inflight.subprocess, "run", fake)
    with pytest.raises(inflight.InFlightError) as err:
        inflight.check(repo, ["THL-35"])
    assert "PR #9" in err.value.message
    assert "token" not in " ".join(seen["argv"]).lower()


def test_gh_failure_is_ignored(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inflight.shutil, "which", lambda _name: "gh")
    real = subprocess.run

    def fake(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if argv[0] == "gh":
            return subprocess.CompletedProcess(argv, 1, "", "ghp_SECRET not logged in")
        return real(argv, **kw)

    monkeypatch.setattr(inflight.subprocess, "run", fake)
    inflight.check(repo, ["THL-35"])


def test_not_a_repo_is_one_plain_line(tmp_path: Path) -> None:
    with pytest.raises(inflight.InFlightError) as err:
        inflight.check(tmp_path / "nope", ["THL-35"])
    assert err.value.code == 2 and "\n" not in err.value.message
