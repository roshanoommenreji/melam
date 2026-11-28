from __future__ import annotations

from pathlib import Path

import pytest

from melam.blueprint.model import BlueprintError
from melam.blueprint.settings import load_settings

GOOD = """
[project]
name = "Melam"
key = "MELAM"
mode = "start"

[ceremony]
tier = "lean"

[lanes]
max = 4
default_model = "sonnet"
executor = "native"

[merge]
mode = "stream"

[mirrors]
jira_project = "MELAM"
confluence_space = "MELAM"
artifact_url_file = ".melam/control-tower.url"
"""


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "melam.toml"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_real_melam_toml_loads(repo: Path) -> None:
    s = load_settings(repo / "melam.toml")
    assert (s.key, s.lanes_max, s.merge_mode) == ("MELAM", 4, "stream")


def test_good_file_loads_every_field(tmp_path: Path) -> None:
    s = load_settings(_write(tmp_path, GOOD))
    assert s.name == "Melam" and s.executor == "native" and s.jira_project == "MELAM"
    assert s.artifact_url_file == ".melam/control-tower.url"


def test_merge_auto_and_url_values_rejected(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError, match=r"merge\.auto"):
        load_settings(_write(tmp_path, GOOD.replace('mode = "stream"', "auto = true")))
    with pytest.raises(BlueprintError, match="merge"):
        both = GOOD.replace('mode = "stream"', 'mode = "stream"\nauto = 1')
        load_settings(_write(tmp_path, both))
    for bad in ("https://x.example", "me@x.y", "<site>.atlassian.net"):
        with pytest.raises(BlueprintError, match="address"):
            text = GOOD.replace('"MELAM"\nconfluence', f'"{bad}"\nconfluence')
            load_settings(_write(tmp_path, text))


def test_unknown_table_or_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError, match="unknown table"):
        load_settings(_write(tmp_path, GOOD + "\n[extra]\nx = 1\n"))
    with pytest.raises(BlueprintError, match=r"unknown key.*lanes\.color"):
        load_settings(_write(tmp_path, GOOD.replace("[lanes]", '[lanes]\ncolor = "red"')))


@pytest.mark.parametrize("bad", ["0", "9", '"4"'])
def test_lanes_max_must_be_1_to_8(tmp_path: Path, bad: str) -> None:
    with pytest.raises(BlueprintError, match=r"lanes\.max"):
        load_settings(_write(tmp_path, GOOD.replace("max = 4", f"max = {bad}")))


def test_bad_enum_rejected(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError, match="executor"):
        load_settings(_write(tmp_path, GOOD.replace('"native"', '"magic"')))


def test_missing_file_is_environment_error(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError) as info:
        load_settings(tmp_path / "melam.toml")
    assert info.value.code == 2
