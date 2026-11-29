"""ACR-004: the enforcement files come from `[guard].files` in melam.toml (K5, K8 rule 2)."""

from __future__ import annotations

import pytest
from helpers import Repo, git

from melam.guard import __main__ as cli
from melam.guard import lock, rules

CI = ".github/workflows/ci.yml"
DEFAULTS = list(rules.DEFAULT_ENFORCEMENT_FILES)


def _all_defaults(repo: Repo) -> None:
    for rel in DEFAULTS:
        repo.write(rel, "x\n")


def _listed(repo: Repo) -> set[str]:
    return set(lock.frozen_files(str(repo.root)))


def test_no_melam_toml_means_the_default_list(repo: Repo) -> None:
    _all_defaults(repo)
    assert set(DEFAULTS) <= _listed(repo)


def test_toml_without_guard_table_or_files_key_means_default(repo: Repo) -> None:
    _all_defaults(repo)
    repo.write("melam.toml", '[project]\nname = "X"\n')
    assert set(DEFAULTS) <= _listed(repo)
    repo.write("melam.toml", "[guard]\n")
    assert set(DEFAULTS) <= _listed(repo)


def test_empty_list_freezes_no_enforcement_files(repo: Repo) -> None:
    _all_defaults(repo)
    repo.write("melam.toml", "[guard]\nfiles = []\n")
    got = _listed(repo)
    assert not got & set(DEFAULTS)
    assert "blueprint/architecture/system.md" in got and "melam/guard/rules.py" in got


def test_custom_list_is_exactly_what_the_lock_lists(repo: Repo) -> None:
    _all_defaults(repo)
    repo.write("ops/pipeline.yml", "x\n")
    repo.write("melam.toml", '[guard]\nfiles = ["ops/pipeline.yml", ".github/workflows/ci.yml"]\n')
    got = _listed(repo)
    assert {"ops/pipeline.yml", CI} <= got
    assert not got & (set(DEFAULTS) - {CI})
    n = lock.write_lock(str(repo.root), "ARCH-1.1", "2026-11-29")
    assert n == len(got)
    assert set(lock.read_tree_lock(str(repo.root)).files) == got  # type: ignore[union-attr]


def test_listed_file_that_does_not_exist_is_skipped(repo: Repo) -> None:
    repo.write("melam.toml", '[guard]\nfiles = ["not/there.yml"]\n')
    assert "not/there.yml" not in _listed(repo)


@pytest.mark.parametrize(
    "entry",
    [
        '"/etc/ci.yml"',
        '"C:/x/ci.yml"',
        '"..\\\\x"',
        '"a/../b.yml"',
        '"../x.yml"',
        '"a\\\\b.yml"',
        '"*.yml"',
        '"a?.yml"',
        '"a[1].yml"',
        '"https://x.example/ci.yml"',
        '"me@x.y"',
        '""',
        "5",
        "true",
        "[]",
    ],
)
def test_bad_entries_raise_one_plain_line(repo: Repo, entry: str) -> None:
    repo.write("melam.toml", f"[guard]\nfiles = [{entry}]\n")
    with pytest.raises(lock.LockError) as info:
        lock.frozen_files(str(repo.root))
    assert "guard.files" in str(info.value) and "\n" not in str(info.value)


@pytest.mark.parametrize(
    "body",
    ['files = "ci.yml"', "files = 3", 'files = ["a.yml"]\nextra = 1', 'other = ["a"]'],
)
def test_bad_shape_or_unknown_key_raises(repo: Repo, body: str) -> None:
    repo.write("melam.toml", f"[guard]\n{body}\n")
    with pytest.raises(lock.LockError, match="guard"):
        lock.frozen_files(str(repo.root))


def test_guard_must_be_a_table(repo: Repo) -> None:
    repo.write("melam.toml", 'guard = "x"\n')
    with pytest.raises(lock.LockError, match="guard"):
        lock.frozen_files(str(repo.root))


def test_unreadable_melam_toml_raises_not_guesses(repo: Repo) -> None:
    repo.write("melam.toml", "not = [valid")
    with pytest.raises(lock.LockError, match="melam.toml"):
        lock.frozen_files(str(repo.root))


def test_other_keys_in_melam_toml_are_not_the_guards_business(repo: Repo) -> None:
    """Only `guard.files` is read; any other problem in melam.toml is `melam check`'s."""
    repo.write("melam.toml", '[bogus]\nx = 1\n[guard]\nfiles = ["ops/p.yml"]\n')
    repo.write("ops/p.yml", "x\n")
    assert "ops/p.yml" in _listed(repo)


def test_verify_passes_with_empty_list_and_no_ci_in_the_lock(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.write(CI, "name: ci\n")
    repo.write("melam.toml", "[guard]\nfiles = []\n")
    repo.relock("ARCH-1.1")
    assert CI not in lock.read_tree_lock(str(repo.root)).files  # type: ignore[union-attr]
    repo.commit("pilot-style project")
    git(repo.root, "push", "-q", "origin", "main")
    repo.switch_new("wp/x")
    repo.write(CI, "name: ci\non: push\n")  # Dependabot-style edit of an unlisted file
    repo.commit("bump")
    monkeypatch.chdir(repo.root)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    assert cli.main(["verify"]) == 0


def test_verify_fails_for_a_default_project_whose_lock_misses_ci(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without `[guard]` the default list applies, so a ci.yml missing from the lock is caught."""
    repo.write(CI, "name: ci\n")
    repo.commit("ci without lock entry")
    monkeypatch.chdir(repo.root)
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    assert cli.main(["verify"]) == 1
    assert f"{CI} is frozen but not listed" in capsys.readouterr().err
