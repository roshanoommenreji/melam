"""Fixtures. Helpers live in helpers.py (importlib mode does not put this dir on sys.path)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from helpers import Repo, make_repo  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in list(os.environ):
        if k.startswith("GIT_") or k == "GITHUB_HEAD_REF":
            monkeypatch.delenv(k, raising=False)


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return make_repo(tmp_path, with_lock=True)


@pytest.fixture
def repo_nolock(tmp_path: Path) -> Repo:
    return make_repo(tmp_path, with_lock=False)
