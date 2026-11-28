"""Fixtures. Helpers live in lanes_helpers.py (importlib mode does not put this dir on sys.path)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from lanes_helpers import make_project  # noqa: E402


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A throwaway Melam project: the real blueprint and melam.toml, an empty .melam."""
    return make_project(tmp_path / "proj")
