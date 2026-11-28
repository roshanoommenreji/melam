"""`melam acr new` (WP-11, contracts K6 and K8). Every repo is a throwaway under tmp_path."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

import pytest

from melam.acr import cli, new
from melam.guard import lock, rules

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
SECTIONS = ("## Why", "## Change", "## Alternatives considered", "## Impact", "## Migration")


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(
        [*GIT, *args], cwd=cwd, capture_output=True, text=True, check=False, timeout=60
    )
    assert p.returncode == 0, f"git {args}: {p.stderr}"
    return p.stdout.strip()


@pytest.fixture(autouse=True)
def _chdir_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in list(os.environ):
        if k.startswith("GIT_"):
            monkeypatch.delenv(k, raising=False)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo with a lock (ARCH-1.1), one ACR doc and a pushed origin/main."""
    root, origin = tmp_path / "repo", tmp_path / "origin.git"
    root.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.autocrlf", "false")
    (root / "blueprint/architecture").mkdir(parents=True)
    (root / "blueprint/architecture/system.md").write_text("# s\n", encoding="utf-8")
    (root / "blueprint/changes").mkdir(parents=True)
    (root / "blueprint/changes/ACR-001-first.md").write_text("# ACR-001\n", encoding="utf-8")
    (root / "README.md").write_text("r\n", encoding="utf-8")
    lock.write_lock(str(root), "ARCH-1.1", "2026-11-28")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    git(root, "remote", "add", "origin", str(origin))
    git(root, "push", "-q", "-u", "origin", "main")
    return root


def test_picks_next_number(repo: Path, tmp_path: Path) -> None:
    # ACR-001 is a doc on main; ACR-002 only a local branch; ACR-004 only a remote branch.
    git(repo, "branch", "acr/ACR-002-local-only")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    git(other, "switch", "-q", "-c", "acr/ACR-004-remote-only")
    git(other, "commit", "-q", "--allow-empty", "-m", "x")
    git(other, "push", "-q", "origin", "acr/ACR-004-remote-only")

    doc = new.new_acr(str(repo), "next-thing")

    assert doc == "blueprint/changes/ACR-005-next-thing.md"
    assert git(repo, "branch", "--show-current") == "acr/ACR-005-next-thing"
    assert (repo / doc).is_file()


def test_first_number_is_001_without_any_acr(tmp_path: Path) -> None:
    root, origin = tmp_path / "r", tmp_path / "o.git"
    root.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("r\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    git(root, "remote", "add", "origin", str(origin))
    git(root, "push", "-q", "-u", "origin", "main")
    doc = new.new_acr(str(root), "very-first")
    assert doc == "blueprint/changes/ACR-001-very-first.md"
    assert "(none) → ARCH-1.0" in (root / doc).read_text(encoding="utf-8")


def test_refuses_dirty_tree(repo: Path) -> None:
    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    with pytest.raises(new.Refused, match="uncommitted"):
        new.new_acr(str(repo), "x")
    assert git(repo, "branch", "--show-current") == "main"
    # a staged change counts too
    git(repo, "add", "README.md")
    with pytest.raises(new.Refused, match="uncommitted"):
        new.new_acr(str(repo), "x")


@pytest.mark.parametrize("slug", ["", "Upper", "has space", "under_score", "../x", "a/b", "x" * 41])
def test_refuses_bad_slug(repo: Path, slug: str) -> None:
    with pytest.raises(new.Refused, match="slug"):
        new.new_acr(str(repo), slug)
    assert git(repo, "branch", "--list", "acr/*") == ""


def test_doc_has_k8_fields_and_kind(repo: Path) -> None:
    doc = new.new_acr(str(repo), "tighten-things")
    text = (repo / doc).read_text(encoding="utf-8")
    assert text.startswith("# ACR-002: Tighten things\n")
    for row in ("| Kind |", "| Version |", "| Affects |", "| Impact |", "| Status |"):
        assert row in text
    for section in SECTIONS + ("## Rollback",):
        assert section in text
    assert "ARCH-1.1 → ARCH-1.2" in text
    assert rules.parse_kind(text) == "minor"
    assert "\r" not in text

    git(repo, "switch", "-q", "main")
    major = new.new_acr(str(repo), "break-things", kind="major")
    mtext = (repo / major).read_text(encoding="utf-8")
    assert "ARCH-1.1 → ARCH-2.0" in mtext
    assert rules.parse_kind(mtext) == "major"


def test_branch_starts_from_up_to_date_origin_main(repo: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    (other / "NEW.md").write_text("n\n", encoding="utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "newer")
    git(other, "push", "-q", "origin", "main")

    new.new_acr(str(repo), "fresh")

    assert (repo / "NEW.md").is_file()
    assert git(repo, "rev-parse", "HEAD") == git(repo, "rev-parse", "origin/main")


def test_refuses_without_origin(tmp_path: Path) -> None:
    root = tmp_path / "r"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "a").write_text("a", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "i")
    with pytest.raises(new.EnvProblem, match="origin"):
        new.new_acr(str(root), "x")


def test_run_prints_doc_path_and_exit_codes(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)
    ns = argparse.Namespace(command="acr", acr_command="new", slug="via-run", kind="minor")
    assert cli.run(ns) == 0
    assert capsys.readouterr().out.strip() == "blueprint/changes/ACR-002-via-run.md"

    git(repo, "switch", "-q", "main")
    bad = argparse.Namespace(command="acr", acr_command="new", slug="Bad Slug", kind="minor")
    assert cli.run(bad) == 1
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "Traceback" not in err

    (repo / "README.md").write_text("dirty\n", encoding="utf-8")
    ok = argparse.Namespace(command="acr", acr_command="new", slug="fine", kind="minor")
    assert cli.run(ok) == 1


def test_run_outside_repo_is_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    ns = argparse.Namespace(command="acr", acr_command="new", slug="x", kind="minor")
    assert cli.run(ns) == 2
    assert "git repository" in capsys.readouterr().err


def test_main_parses_argv(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)
    assert cli.main(["new", "from-main", "--kind", "major"]) == 0
    assert capsys.readouterr().out.strip() == "blueprint/changes/ACR-002-from-main.md"
    assert cli.main(["new"]) == 2  # usage
    assert cli.main(["new", "x", "--kind", "huge"]) == 2
    assert cli.main([]) == 2
