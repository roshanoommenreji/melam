"""The approved baseline, as the frozen lock on main records it (read only, through `melam.guard`).

The version is the lock's own `version`. The approval record is the commit that last changed
`blueprint/BASELINE.lock` on main's first-parent history: the merge of the PR Roshan approved.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from melam.guard import gitio, lock, rules


@dataclass(frozen=True)
class Baseline:
    version: str  # "ARCH-1.0"
    ref: str  # "origin/main" or "main"
    commit: str  # short hash of the approving merge
    date: str  # ISO date of that merge
    subject: str


def read_baseline(repo: Path) -> Baseline | None:
    """The effective baseline, or None when there is none (Inception) or git cannot say."""
    root = str(repo)
    try:
        effective = lock.effective_lock(root)
        if effective is None:
            return None
        record = gitio.last_commit_touching(root, effective.ref, rules.LOCK_PATH)
    except (lock.LockError, gitio.GitError, OSError):
        return None
    commit, date, subject = (record[0], record[2][:10], record[3]) if record else ("", "", "")
    return Baseline(effective.lock.version, effective.ref, commit, date, subject)
