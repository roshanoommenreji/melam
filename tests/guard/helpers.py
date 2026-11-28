"""Helpers: throwaway git repos under tmp_path. Never touches the real repo."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from melam.guard import hook, lock

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]

FILES = {
    "blueprint/architecture/system.md": "# system\n",
    "blueprint/contracts/K1-blueprint-files.md": "# K1\n",
    "melam/guard/rules.py": "X = 1\n",
    "scripts/dev/install-hooks.sh": "#!/usr/bin/env bash\n",
    "README.md": "readme\n",
}


def git(cwd: Path, *args: str, check: bool = True) -> str:
    p = subprocess.run(
        [*GIT, *args], cwd=cwd, capture_output=True, text=True, check=False, timeout=30
    )
    if check and p.returncode != 0:
        raise AssertionError(f"git {args} failed: {p.stderr}")
    return p.stdout.strip()


@dataclass
class Repo:
    root: Path
    origin: Path

    def write(self, rel: str, text: str) -> None:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode())

    def commit(self, msg: str = "c") -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", msg)

    def switch_new(self, branch: str) -> None:
        git(self.root, "switch", "-q", "-c", branch)

    def relock(self, version: str) -> None:
        lock.write_lock(str(self.root), version, "2026-11-23")


def make_repo(tmp_path: Path, *, with_lock: bool, push: bool = True) -> Repo:
    root = tmp_path / "repo"
    origin = tmp_path / "origin.git"
    root.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.autocrlf", "false")
    repo = Repo(root, origin)
    for rel, text in FILES.items():
        repo.write(rel, text)
    if with_lock:
        repo.relock("ARCH-1.0")
    repo.commit("init")
    git(root, "remote", "add", "origin", str(origin))
    if push:
        git(root, "push", "-q", "-u", "origin", "main")
    return repo


def decide(repo: Repo, tool: str, **tool_input: str) -> str | None:
    return hook.decide({"tool_name": tool, "tool_input": tool_input, "cwd": str(repo.root)})
