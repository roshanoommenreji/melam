"""Fixtures for the render tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]
