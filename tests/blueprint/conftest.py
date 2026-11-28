"""Fixtures. Builders live in bp_helpers.py (importlib mode does not put this dir on sys.path)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from bp_helpers import HEADER  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo() -> Path:
    return REPO


@pytest.fixture
def write_work(tmp_path: Path) -> Callable[[str], Path]:
    def write(body: str) -> Path:
        path = tmp_path / "work.toml"
        path.write_text(HEADER + body, encoding="utf-8", newline="\n")
        return path

    return write
