from __future__ import annotations

from pathlib import Path

import pytest
from helpers import Repo, git

from melam.guard import __main__ as cli

FROZEN = "blueprint/contracts/K1-blueprint-files.md"
DOC = "# ACR-001\n\n| Field | Value |\n|---|---|\n| Kind | {kind} |\n"


def run(repo: Repo, monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.chdir(repo.root)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    return cli.main(list(argv))


def acr_change(repo: Repo, kind: str = "minor (additive)") -> None:
    repo.switch_new("acr/ACR-001-more")
    repo.write("blueprint/changes/ACR-001-more.md", DOC.format(kind=kind))
    repo.write(FROZEN, "# K1 changed\n")


def test_precommit_refuses_main(repo: Repo, monkeypatch: pytest.MonkeyPatch,
                                capsys: pytest.CaptureFixture[str]) -> None:
    repo.write("README.md", "x\n")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 1
    err = capsys.readouterr().err.strip()
    assert "main" in err and "\n" not in err and "Traceback" not in err


def test_precommit_first_commit_on_main_allowed(tmp_path: Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "fresh"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "a.txt").write_text("a\n")
    git(root, "add", "-A")
    monkeypatch.chdir(root)
    assert cli.main(["pre-commit"]) == 0
    git(root, "commit", "-q", "-m", "first")
    (root / "a.txt").write_text("b\n")
    git(root, "add", "-A")
    assert cli.main(["pre-commit"]) == 1


def test_precommit_frozen_off_acr_refused(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.switch_new("wp/x")
    repo.write(FROZEN, "changed\n")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 1
    git(repo.root, "reset", "-q")
    repo.write("README.md", "other\n")
    git(repo.root, "checkout", "--", FROZEN)
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 0


def test_precommit_lock_hash_mismatch(repo: Repo, monkeypatch: pytest.MonkeyPatch,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    acr_change(repo)
    repo.relock("ARCH-1.1")
    repo.write(FROZEN, "# changed again after locking\n")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 1
    assert "K1-blueprint-files.md" in capsys.readouterr().err


def test_precommit_accepts_valid_acr_and_needs_version_bump(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    acr_change(repo)
    repo.relock("ARCH-1.0")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 1  # version not higher
    repo.relock("ARCH-1.1")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 0


def test_precommit_acr_without_doc_refused(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.switch_new("acr/ACR-001-more")
    repo.write(FROZEN, "changed\n")
    git(repo.root, "add", "-A")
    assert run(repo, monkeypatch, "pre-commit") == 1


def test_verify_clean_branch_passes(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.switch_new("wp/x")
    repo.write("README.md", "new\n")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 0


def test_verify_detects_one_byte_change(repo: Repo, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    repo.switch_new("wp/x")
    repo.write("melam/guard/rules.py", "X = 2\n")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 1
    err = capsys.readouterr().err
    assert "melam/guard/rules.py" in err and "Traceback" not in err


def test_verify_requires_version_bump_on_acr(repo: Repo, monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    acr_change(repo)
    repo.relock("ARCH-1.0")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 1
    assert "version" in capsys.readouterr().err.lower()
    repo.relock("ARCH-2.0")  # minor ACR must not bump major
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 1
    repo.relock("ARCH-1.1")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 0


def test_verify_major_kind_needs_major_bump(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    acr_change(repo, "major (breaks something)")
    repo.relock("ARCH-1.1")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 1
    repo.relock("ARCH-2.0")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 0


def test_verify_lock_not_updated_or_no_doc(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.switch_new("acr/ACR-001-more")
    repo.write(FROZEN, "changed\n")
    repo.commit()
    assert run(repo, monkeypatch, "verify") == 1  # no doc, stale lock


def test_verify_inception_lock_must_match(repo_nolock: Repo,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    repo_nolock.switch_new("wp/inception")
    assert run(repo_nolock, monkeypatch, "verify") == 0  # no lock at all
    repo_nolock.relock("ARCH-1.0")
    repo_nolock.write("blueprint/architecture/system.md", "drift\n")
    assert run(repo_nolock, monkeypatch, "verify") == 1
    repo_nolock.relock("ARCH-1.0")
    assert run(repo_nolock, monkeypatch, "verify") == 0


def test_lock_refused_off_acr_when_effective(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.switch_new("wp/x")
    assert run(repo, monkeypatch, "lock", "--version", "ARCH-1.1") == 1
    git(repo.root, "switch", "-q", "-c", "acr/ACR-004-z")
    assert run(repo, monkeypatch, "lock", "--version", "ARCH-1.0") == 1  # not higher
    assert run(repo, monkeypatch, "lock", "--version", "ARCH-1.1") == 0
    assert 'version = "ARCH-1.1"' in (repo.root / "blueprint/BASELINE.lock").read_text()


def test_lock_inception_and_status(repo_nolock: Repo, monkeypatch: pytest.MonkeyPatch,
                                   capsys: pytest.CaptureFixture[str]) -> None:
    assert run(repo_nolock, monkeypatch, "status") == 0
    assert "No baseline in force yet (Inception)." in capsys.readouterr().out
    assert run(repo_nolock, monkeypatch, "lock", "--version", "ARCH-1.0") == 0
    text = (repo_nolock.root / "blueprint/BASELINE.lock").read_text()
    assert "blueprint/BASELINE.lock" not in text.split("[files]")[1]
    assert '"melam/guard/rules.py" = "sha256:' in text


def test_status_reports_approval(repo: Repo, monkeypatch: pytest.MonkeyPatch,
                                 capsys: pytest.CaptureFixture[str]) -> None:
    assert run(repo, monkeypatch, "status") == 0
    out = capsys.readouterr().out
    assert "ARCH-1.0" in out and "4 files" in out and "matches" in out and "init" in out


def test_status_credits_the_merge_not_the_inner_commit(  # ACR-001
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    acr_change(repo)
    repo.relock("ARCH-1.1")
    repo.commit("feat: inner commit that changed the lock")
    git(repo.root, "switch", "-q", "main")
    git(repo.root, "merge", "-q", "--no-ff", "-m",
        "Merge pull request #7 from someone/acr/ACR-001-more", "acr/ACR-001-more")
    git(repo.root, "push", "-q", "origin", "main")
    merge = git(repo.root, "rev-parse", "--short", "HEAD")
    assert run(repo, monkeypatch, "status") == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith(f"Approved by the merge {merge} (")
    assert ", PR #7)" in last and "inner commit" not in last


def test_status_reads_squash_pr_number(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    acr_change(repo)
    repo.relock("ARCH-1.1")
    repo.commit("feat: squashed ACR (#12)")
    git(repo.root, "switch", "-q", "main")
    git(repo.root, "merge", "-q", "--ff-only", "acr/ACR-001-more")
    git(repo.root, "push", "-q", "origin", "main")
    assert run(repo, monkeypatch, "status") == 0
    assert ", PR #12)" in capsys.readouterr().out
