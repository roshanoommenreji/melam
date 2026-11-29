from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import Repo, decide, git

from melam.guard import gitio, hook, lock

FROZEN = "blueprint/contracts/K1-blueprint-files.md"
SRC_ROOT = Path(__file__).resolve().parents[2]


def test_no_lock_means_nothing_frozen(repo_nolock: Repo) -> None:
    assert decide(repo_nolock, "Edit", file_path=str(repo_nolock.root / FROZEN)) is None
    assert decide(repo_nolock, "Bash", command="echo x > " + FROZEN) is None
    # merge rules still apply
    assert decide(repo_nolock, "Bash", command="gh pr merge 3") is not None
    assert decide(repo_nolock, "Bash", command="git push origin main") is not None


def test_edit_frozen_denied_off_acr(repo: Repo) -> None:
    repo.switch_new("wp/x")
    reason = decide(repo, "Edit", file_path=str(repo.root / FROZEN))
    assert reason is not None
    assert "ARCH-1.0" in reason and "acr/ACR-nnn" in reason and "ARCH-1.1" in reason
    assert decide(repo, "Write", file_path=str(repo.root / "README.md")) is None
    assert decide(repo, "MultiEdit", file_path=str(repo.root / "melam/guard/rules.py"))
    nb = decide(repo, "NotebookEdit", notebook_path=str(repo.root / "blueprint/contracts/n.ipynb"))
    assert nb is not None


def test_edit_frozen_allowed_on_acr_with_doc(repo: Repo) -> None:
    repo.switch_new("acr/ACR-001-more")
    repo.write("blueprint/changes/ACR-001-more.md", "# ACR-001\n")
    assert decide(repo, "Edit", file_path=str(repo.root / FROZEN)) is None


def test_edit_frozen_denied_on_acr_without_doc(repo: Repo) -> None:
    repo.switch_new("acr/ACR-001-more")
    reason = decide(repo, "Edit", file_path=str(repo.root / FROZEN))
    assert reason is not None and "ACR doc first" in reason
    # writing the ACR doc itself is fine
    doc = repo.root / "blueprint/changes/ACR-001-more.md"
    assert decide(repo, "Write", file_path=str(doc)) is None


def test_windows_absolute_path_and_case_normalised(repo: Repo) -> None:
    repo.switch_new("wp/x")
    p = (str(repo.root) + "/" + FROZEN).replace("/", "\\").upper()
    assert decide(repo, "Edit", file_path=p) is not None
    # relative path resolves against cwd
    assert decide(repo, "Edit", file_path="Blueprint\\Contracts\\K1-blueprint-files.md") is not None
    # outside the repo
    assert decide(repo, "Edit", file_path=str(repo.root.parent / "blueprint/contracts/x")) is None


def test_gh_pr_merge_denied(repo: Repo) -> None:
    repo.switch_new("acr/ACR-001-more")
    assert decide(repo, "Bash", command="gh pr merge 4 --squash --admin") is not None
    assert decide(repo, "PowerShell", command="gh pr merge") is not None
    assert decide(repo, "Bash", command="gh pr create --fill") is None


@pytest.mark.parametrize(
    "cmd",
    [
        "git push origin main",
        "git push -f origin HEAD:main",
        "git push --force-with-lease origin refs/heads/main",
        "git push origin +main",
    ],
)
def test_git_push_main_denied_when_origin_main_exists(repo: Repo, cmd: str) -> None:
    repo.switch_new("wp/x")
    assert decide(repo, "Bash", command=cmd) is not None


def test_first_publish_allowed(tmp_path: Path) -> None:
    from helpers import make_repo

    r = make_repo(tmp_path, with_lock=False, push=False)
    assert decide(r, "Bash", command="git push -u origin main") is None
    assert decide(r, "PowerShell", command="git push origin main") is None


def test_push_feature_branch_allowed(repo: Repo) -> None:
    repo.switch_new("wp/x")
    cmds = ("git push -u origin wp/x", "git push origin acr/ACR-001-x", "git push origin --tags")
    for cmd in cmds:
        assert decide(repo, "Bash", command=cmd) is None
    assert decide(repo, "Bash", command="git push") is None  # implicit, on wp/x


def test_git_merge_denied_only_on_main(repo: Repo) -> None:
    assert decide(repo, "Bash", command="git merge wp/x") is not None
    repo.switch_new("wp/x")
    assert decide(repo, "Bash", command="git merge main") is None


def test_shell_write_to_frozen_path_denied(repo: Repo) -> None:
    repo.switch_new("wp/x")
    assert decide(repo, "Bash", command=f"echo x > {FROZEN}") is not None
    assert decide(repo, "Bash", command=f"echo x >> '{FROZEN}'") is not None
    cmd = "Set-Content -Path blueprint\\contracts\\K1-blueprint-files.md -Value x"
    assert decide(repo, "PowerShell", command=cmd) is not None
    assert decide(repo, "Bash", command="sed -i s/a/b/ melam/guard/rules.py") is not None
    assert decide(repo, "Bash", command="rm -rf blueprint/contracts") is not None
    assert decide(repo, "Bash", command=f"cat {FROZEN} > /tmp/copy.md") is None
    assert decide(repo, "Bash", command="echo x > notes.txt") is None
    repo.switch_new("acr/ACR-002-y")
    assert decide(repo, "Bash", command=f"echo x > {FROZEN}") is None


CI = ".github/workflows/ci.yml"


def _list_on_main(repo: Repo, *rels: str, config: str | None = None) -> None:
    """Commit the files and a lock that lists them to origin/main (from main)."""
    for rel in rels:
        repo.write(rel, "name: ci\n")
    if config is not None:
        repo.write("melam.toml", config)
    repo.relock("ARCH-1.1")
    repo.commit("list enforcement files")
    git(repo.root, "push", "-q", "origin", "main")


def test_ci_workflow_is_frozen_off_acr(repo: Repo) -> None:
    """ACR-002: the workflow that runs arch-verify is under the baseline (ACR-004: once listed)."""
    _list_on_main(repo, CI)
    repo.switch_new("wp/x")
    reason = decide(repo, "Edit", file_path=str(repo.root / CI))
    assert reason is not None and CI in reason and "acr/ACR-nnn" in reason
    assert decide(repo, "Write", file_path=str(repo.root / ".github\\Workflows\\CI.yml"))
    assert decide(repo, "Bash", command=f"echo x > {CI}") is not None
    # the sibling files stay free
    assert decide(repo, "Write", file_path=str(repo.root / ".github/rulesets/main.json")) is None
    assert decide(repo, "Write", file_path=str(repo.root / ".github/workflows/other.yml")) is None
    repo.switch_new("acr/ACR-002-ci")
    assert decide(repo, "Edit", file_path=str(repo.root / CI)) is not None  # no doc yet
    repo.write("blueprint/changes/ACR-002-ci.md", "# ACR-002\n")
    assert decide(repo, "Edit", file_path=str(repo.root / CI)) is None


def test_unlisted_ci_workflow_is_free(repo: Repo) -> None:
    """ACR-004: a project whose lock does not list ci.yml can edit it (Dependabot)."""
    repo.write(CI, "name: ci\n")
    repo.write("melam.toml", "[guard]\nfiles = []\n")
    repo.relock("ARCH-1.1")
    repo.commit("project without enforcement files")
    git(repo.root, "push", "-q", "origin", "main")
    assert CI not in lock.build_files(str(repo.root))
    repo.switch_new("wp/x")
    assert decide(repo, "Edit", file_path=str(repo.root / CI)) is None
    assert decide(repo, "Bash", command=f"echo x > {CI}") is None
    # the rest of the baseline is still frozen
    assert decide(repo, "Edit", file_path=str(repo.root / FROZEN)) is not None


def test_custom_enforcement_list_is_frozen_once_locked(repo: Repo) -> None:
    other = "ops/pipeline.yml"
    _list_on_main(repo, other, CI, config='[guard]\nfiles = ["ops/pipeline.yml"]\n')
    assert other in lock.build_files(str(repo.root)) and CI not in lock.build_files(str(repo.root))
    repo.switch_new("wp/x")
    assert decide(repo, "Edit", file_path=str(repo.root / other)) is not None
    assert decide(repo, "Edit", file_path=str(repo.root / CI)) is None


def test_ci_workflow_is_listed_by_lock_and_fail_closed(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.write(CI, "name: ci\n")
    n = lock.write_lock(str(repo.root), "ARCH-1.1", "2026-11-28")
    assert CI in lock.build_files(str(repo.root)) and n == len(lock.build_files(str(repo.root)))

    def boom(*_a: object, **_k: object) -> None:
        raise gitio.GitError("git unavailable")

    monkeypatch.setattr(gitio, "run", boom)
    assert decide(repo, "Write", file_path=str(repo.root / CI)) is not None


def test_fail_closed_on_git_error(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise gitio.GitError("git unavailable")

    monkeypatch.setattr(gitio, "run", boom)
    assert decide(repo, "Edit", file_path=str(repo.root / FROZEN)) is not None
    assert decide(repo, "Write", file_path=str(repo.root / "melam/guard/x.py")) is not None
    assert decide(repo, "Edit", file_path=str(repo.root / "README.md")) is None
    assert decide(repo, "Read", file_path=str(repo.root / FROZEN)) is None


def test_fail_closed_covers_lock_and_hook_files(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise gitio.GitError("git unavailable")

    monkeypatch.setattr(gitio, "run", boom)
    for rel in (
        "blueprint/BASELINE.lock",
        "scripts/dev/install-hooks.sh",
        ".claude/settings.json",
        "plugin/hooks/hooks.json",
    ):
        assert decide(repo, "Write", file_path=str(repo.root / rel)) is not None, rel
    assert decide(repo, "Write", file_path=str(repo.root / "blueprint/changes/a.md")) is None


def test_deadline_reached_fails_closed(repo: Repo) -> None:
    gitio.set_deadline(-1.0)
    try:
        assert decide(repo, "Edit", file_path=str(repo.root / FROZEN)) is not None
        assert decide(repo, "Edit", file_path=str(repo.root / "README.md")) is None
    finally:
        gitio.set_deadline(None)


def test_gh_api_pull_merge_denied(repo: Repo) -> None:
    repo.switch_new("wp/x")
    cmd = "gh api -X PUT repos/o/r/pulls/7/merge -f merge_method=squash"
    assert decide(repo, "Bash", command=cmd) is not None
    assert decide(repo, "PowerShell", command="gh api repos/o/r/pulls/7") is None


def test_fail_closed_on_corrupt_lock(repo: Repo) -> None:
    repo.switch_new("wp/x")
    git(repo.root, "switch", "-q", "main")
    repo.write("blueprint/BASELINE.lock", "not = [valid")
    repo.commit("bad lock")
    git(repo.root, "push", "-q", "origin", "main")
    repo.switch_new("wp/y")
    assert decide(repo, "Edit", file_path=str(repo.root / FROZEN)) is not None
    assert decide(repo, "Edit", file_path=str(repo.root / "README.md")) is None


def test_unknown_tool_allowed(repo: Repo) -> None:
    assert decide(repo, "Read", file_path=str(repo.root / FROZEN)) is None
    assert decide(repo, "Grep", pattern="x") is None


def _run_hook(cwd: Path, stdin: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(SRC_ROOT)}
    env.pop("GITHUB_HEAD_REF", None)
    return subprocess.run(
        [sys.executable, "-m", "melam.guard", "hook"],
        cwd=cwd, input=stdin, capture_output=True, text=True, env=env, timeout=30, check=False,
    )


def test_malformed_stdin_allows(repo: Repo) -> None:
    for bad in ("", "{not json", "[]", '{"tool_name": 5}', "null"):
        p = _run_hook(repo.root, bad)
        assert p.returncode == 0 and p.stdout == "", bad
    assert hook.decide({"tool_name": "Edit", "tool_input": "oops"}) is None


def test_hook_latency_under_two_seconds(repo: Repo) -> None:
    repo.switch_new("wp/x")
    payload = json.dumps(
        {
            "tool_name": "Edit",
            "tool_input": {"file_path": str(repo.root / FROZEN)},
            "cwd": str(repo.root),
        }
    )
    t0 = time.perf_counter()
    p = _run_hook(repo.root, payload)
    elapsed = time.perf_counter() - t0
    assert p.returncode == 0
    out = json.loads(p.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse" and out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"]
    assert elapsed < 2.0, elapsed
