from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from conftest import FakeAtlassian, Run

FLAGS = ["--apply", "--create-space", "--create-project"]


def test_page_tree_and_homepage_update(repo: Path, fake: FakeAtlassian, run: Run) -> None:
    assert run(*FLAGS) == 0
    assert fake.space is not None
    home = fake.space["homepageId"]
    titles = {p["title"]: p for p in fake.pages.values()}
    assert titles["Melam"]["id"] == home  # the homepage was updated in place
    assert titles["Melam"]["version"]["number"] == 2
    assert "generated from the repository" in titles["Melam"]["value"]
    base = titles["Architecture baseline ARCH-1.0 (proposed)"]
    for name in ("Method", base["title"], "Low-level design"):
        assert titles[name]["parentId"] == home
    assert titles["System architecture"]["parentId"] == base["id"]
    assert titles["K1: files"]["parentId"] == base["id"]
    assert titles["K2: plan"]["parentId"] == base["id"]
    assert titles["C01 Alpha"]["parentId"] == titles["Low-level design"]["id"]
    assert titles["C02 Beta"]["parentId"] == titles["Low-level design"]["id"]


def test_title_under_wrong_parent_is_an_error(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(*FLAGS) == 0
    titles = {p["title"]: p for p in fake.pages.values()}
    titles["Method"]["parentId"] = titles["Low-level design"]["id"]  # moved by hand
    capsys.readouterr()
    mark = fake.mark()
    assert run("--apply") == 1
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1 and "Method" in err and "another parent" in err
    assert fake.writes_since(mark) == []


def test_title_clash_under_a_page_that_does_not_exist_yet_is_an_error(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(*FLAGS) == 0
    titles = {p["title"]: p for p in fake.pages.values()}
    del fake.pages[titles["Low-level design"]["id"]]  # its children now sit under nothing
    capsys.readouterr()
    assert run("--apply") == 1
    assert "C01 Alpha" in capsys.readouterr().err
