from __future__ import annotations

import pytest

from melam.guard import lock, rules


def test_crlf_and_lf_hash_equal() -> None:
    assert lock.hash_bytes(b"a\r\nb\r\n") == lock.hash_bytes(b"a\nb\n")
    assert lock.hash_bytes(b"a\nb") != lock.hash_bytes(b"a\nc")
    assert lock.hash_bytes(b"").startswith("sha256:")


def test_windows_path_normalised_pure() -> None:
    rel = rules.to_repo_relative("C:\\Repo\\Blueprint\\Contracts\\K1.md", "c:/repo", None)
    assert rel == "Blueprint/Contracts/K1.md"
    assert rules.to_repo_relative("/c/repo/a/../b.md", "C:/repo", None) == "b.md"
    assert rules.to_repo_relative("D:\\other\\x", "C:/repo", None) is None
    assert rules.to_repo_relative("sub/x.md", "/r", "/r/dir") == "dir/sub/x.md"
    assert rules.to_repo_relative("/r2/x", "/r", None) is None


def test_frozen_patterns() -> None:
    f = rules.frozen_index([])
    for p in (
        "blueprint/architecture/x.md",
        "BLUEPRINT/contracts/K9.md",
        "melam/guard/new.py",
        "blueprint/BASELINE.lock",
    ):
        assert rules.is_frozen(p, f), p
    # ACR-004: an enforcement file is frozen when the lock lists it, not by its name
    for p in rules.DEFAULT_ENFORCEMENT_FILES:
        assert not rules.is_frozen(p, f), p
        assert rules.is_frozen(p, rules.frozen_index([p])), p
        assert rules.is_frozen(p.upper(), rules.frozen_index([p])), p
    for p in ("README.md", "melam/guard/notes.md", "melam/guard/sub/a.py",
              "blueprint/changes/a.md"):
        assert not rules.is_frozen(p, f), p


def test_default_enforcement_files_unchanged() -> None:
    assert rules.DEFAULT_ENFORCEMENT_FILES == (
        "scripts/dev/install-hooks.sh",
        ".claude/settings.json",
        "plugin/hooks/hooks.json",
        ".github/workflows/ci.yml",
    )
    assert rules.FROZEN_FILES == rules.DEFAULT_ENFORCEMENT_FILES  # old name kept as an alias


def test_touches_frozen_follows_the_lock_not_the_name() -> None:
    ci = ".github/workflows/ci.yml"
    none, listed = rules.frozen_index([]), rules.frozen_index([ci])
    assert not rules.touches_frozen(ci, none, False)
    assert rules.touches_frozen(ci, listed, False)
    assert not rules.touches_frozen(".github", none, True)
    assert rules.touches_frozen(".github", listed, True)


def test_acr_branch() -> None:
    assert rules.acr_id("acr/ACR-003-new-thing") == "ACR-003"
    for b in ("acr/ACR-3-x", "wp/x", "acr/ACR-003-Bad", "main", ""):
        assert rules.acr_id(b) is None


def test_next_minor_and_bumps() -> None:
    assert rules.next_minor("ARCH-1.4") == "ARCH-1.5"
    assert rules.bump_kind("ARCH-1.0", "ARCH-1.1") == "minor"
    assert rules.bump_kind("ARCH-1.3", "ARCH-2.0") == "major"
    assert rules.bump_kind("ARCH-1.1", "ARCH-1.1") is None
    assert rules.bump_kind("ARCH-2.0", "ARCH-1.9") is None
    assert rules.parse_kind("| Kind | minor (additive) / major |") == "minor"
    assert rules.parse_kind("| Kind | Major (breaks) |") == "major"
    assert rules.parse_kind("nothing") is None


@pytest.mark.parametrize(
    "cmd",
    [
        "gh pr merge 12 --squash",
        "gh -R o/r pr merge",
        "bash -c 'gh pr merge 1'",
        "echo hi && gh pr merge",
        "gh api -X PUT repos/o/r/pulls/3/merge",
    ],
)
def test_facts_gh_merge(cmd: str) -> None:
    assert rules.analyse_shell(cmd).gh_pr_merge


@pytest.mark.parametrize(
    "cmd",
    [
        'git commit -m "gh pr merge and git push origin main"',
        "gh pr create --fill",
        "cat <<'EOF'\ngh pr merge\ngit push origin main\nEOF",
        "echo gh-pr-merge",
    ],
)
def test_facts_harmless(cmd: str) -> None:
    f = rules.analyse_shell(cmd)
    assert not f.gh_pr_merge and not f.pushes and not f.git_merge


@pytest.mark.parametrize(
    "cmd",
    [
        "git push origin main",
        "git push -f origin main",
        "git push --force-with-lease origin +main",
        "git push origin HEAD:main",
        "git push origin HEAD:refs/heads/main",
        "git push origin feature:refs/heads/main",
        "git -C x push upstream main",
        "git push --all",
        "git push origin --delete main",
    ],
)
def test_push_main_hits(cmd: str) -> None:
    (p,) = rules.analyse_shell(cmd).pushes
    assert rules.push_hits_main(p, "wp/x")


@pytest.mark.parametrize(
    "cmd",
    [
        "git push -u origin wp/x",
        "git push origin acr/ACR-001-x",
        "git push origin --tags",
        "git push origin main:feature",
    ],
)
def test_push_other_ok(cmd: str) -> None:
    (p,) = rules.analyse_shell(cmd).pushes
    assert not rules.push_hits_main(p, "wp/x")


def test_implicit_push_depends_on_branch() -> None:
    (p,) = rules.analyse_shell("git push").pushes
    assert rules.push_hits_main(p, "main")
    assert not rules.push_hits_main(p, "wp/x")
    (q,) = rules.analyse_shell("git push origin HEAD").pushes
    assert rules.push_hits_main(q, "main") and not rules.push_hits_main(q, "wp/x")


def test_git_merge_fact() -> None:
    assert rules.analyse_shell("git merge wp/x").git_merge
    assert rules.analyse_shell("git -C . merge --no-ff wp/x").git_merge
    assert not rules.analyse_shell("git merge --abort").git_merge


def test_write_target_extraction() -> None:
    def w(cmd: str) -> list[str]:
        return [p for p, _ in rules.analyse_shell(cmd).write_targets]

    assert w("echo x > blueprint/contracts/K1.md") == ["blueprint/contracts/K1.md"]
    assert w("echo x >> a.txt") == ["a.txt"]
    assert w("cat a > /dev/null 2>&1") == ["/dev/null"]
    assert w("cat blueprint/contracts/K1.md") == []
    assert w("sed -i s/a/b/ f.md") == ["s/a/b/", "f.md"]
    assert w("sed -n 1p f.md") == []
    assert "x.md" in w("echo hi | tee x.md")
    assert w("Set-Content -Path blueprint\\contracts\\K1.md -Value x") == [
        "blueprint\\contracts\\K1.md",
        "x",
    ]
    assert w("cp blueprint/contracts/K1.md /tmp/out") == ["/tmp/out"]
    assert w("rm -rf blueprint/contracts") == ["blueprint/contracts"]
