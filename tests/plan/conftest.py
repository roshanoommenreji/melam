"""Fixtures. Builders live in plan_helpers.py (importlib mode does not put this dir on sys.path)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

REPO = Path(__file__).resolve().parents[2]
CONTRACTS = {f"K{n}" for n in range(1, 9)}


@pytest.fixture
def repo() -> Path:
    return REPO
