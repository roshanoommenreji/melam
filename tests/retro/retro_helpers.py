"""Helpers: throwaway git repos and event logs under tmp_path. Never touch the real repo."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from melam.events import Event

IST = timezone(timedelta(hours=5, minutes=30))
REPO = Path(__file__).resolve().parents[2]
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false"]


def at(hour: int, minute: int = 0, second: int = 0, day: int = 28) -> datetime:
    return datetime(2026, 11, day, hour, minute, second, tzinfo=IST)


def ev(id: str, event: str, when: datetime, *, by: str = "coordinator", ref: str = "") -> Event:
    return Event(when.isoformat(), id, event, by, ref, "")


def write_events(root: Path, events: list[Event]) -> None:
    (root / ".melam").mkdir(exist_ok=True)
    lines = [json.dumps(e.__dict__) for e in events]
    (root / ".melam" / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-11-28T10:00:00+0530",
           "GIT_COMMITTER_DATE": "2026-11-28T10:00:00+0530"}
    p = subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, text=True, check=False,
                       timeout=30, env=env)
    assert p.returncode == 0, f"git {args}: {p.stderr}"
    return p.stdout.strip()


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        git(root, "init", "-q", "-b", "main")
        (root / "melam.toml").write_text('[project]\nname = "Demo"\nkey = "DEMO"\n')

    def commit(self, files: dict[str, str], msg: str = "c") -> str:
        for rel, text in files.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode())
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", msg)
        return git(self.root, "rev-parse", "HEAD")

    def lock(self, version: str = "ARCH-1.0") -> dict[str, str]:
        return {"blueprint/BASELINE.lock": f'version = "{version}"\ncreated = "2026-11-28"\n'}

    def merge_branch(self, name: str, files: dict[str, str], msg: str = "c") -> None:
        git(self.root, "switch", "-q", "-c", name)
        self.commit(files, msg)
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "-m", f"Merge pull request #9 from {name}", name)
