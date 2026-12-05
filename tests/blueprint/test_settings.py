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


def test_guard_files_default_is_none_and_empty_list_is_kept(tmp_path: Path) -> None:
    assert load_settings(_write(tmp_path, GOOD)).guard_files is None
    assert load_settings(_write(tmp_path, GOOD + "\n[guard]\n")).guard_files is None
    assert load_settings(_write(tmp_path, GOOD + "\n[guard]\nfiles = []\n")).guard_files == ()


def test_guard_files_custom_list(tmp_path: Path) -> None:
    text = GOOD + '\n[guard]\nfiles = [".github/workflows/ci.yml", "ops/hooks.json"]\n'
    s = load_settings(_write(tmp_path, text))
    assert s.guard_files == (".github/workflows/ci.yml", "ops/hooks.json")


@pytest.mark.parametrize(
    "entry",
    [
        '"/etc/ci.yml"',
        '"C:/x/ci.yml"',
        '"../x.yml"',
        '"a/../b.yml"',
        '"a\\\\b.yml"',
        '"*.yml"',
        '"a?.yml"',
        '"a[1].yml"',
        '"https://x.example/ci.yml"',
        '"me@x.y"',
        '""',
        "5",
        "true",
    ],
)
def test_guard_files_bad_entries_rejected(tmp_path: Path, entry: str) -> None:
    with pytest.raises(BlueprintError, match=r"guard\.files"):
        load_settings(_write(tmp_path, GOOD + f"\n[guard]\nfiles = [{entry}]\n"))


@pytest.mark.parametrize("body", ['files = "ci.yml"', "files = 3"])
def test_guard_files_must_be_an_array(tmp_path: Path, body: str) -> None:
    with pytest.raises(BlueprintError, match=r"guard\.files"):
        load_settings(_write(tmp_path, GOOD + f"\n[guard]\n{body}\n"))


def test_guard_unknown_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError, match=r"unknown key.*guard\.mode"):
        load_settings(_write(tmp_path, GOOD + '\n[guard]\nmode = "x"\n'))
    with pytest.raises(BlueprintError, match=r"\[guard\] must be a table"):
        load_settings(_write(tmp_path, 'guard = "x"\n' + GOOD))


def test_retro_generated_files_default_empty_and_custom(tmp_path: Path) -> None:
    assert load_settings(_write(tmp_path, GOOD)).retro_generated_files == ()
    assert load_settings(_write(tmp_path, GOOD + "\n[retro]\n")).retro_generated_files == ()
    text = GOOD + '\n[retro]\ngenerated_files = ["ROADMAP.md", "docs/x.md"]\n'
    got = load_settings(_write(tmp_path, text)).retro_generated_files
    assert got == ("ROADMAP.md", "docs/x.md")


@pytest.mark.parametrize("entry", ['"/a.md"', '"../a.md"', '"*.md"', '""', "5", '"me@x.y"'])
def test_retro_generated_files_bad_entries_rejected(tmp_path: Path, entry: str) -> None:
    with pytest.raises(BlueprintError, match=r"retro\.generated_files"):
        load_settings(_write(tmp_path, GOOD + f"\n[retro]\ngenerated_files = [{entry}]\n"))


def test_retro_unknown_key_and_non_array_rejected(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError, match=r"retro\.nope"):
        load_settings(_write(tmp_path, GOOD + "\n[retro]\nnope = 1\n"))
    with pytest.raises(BlueprintError, match=r"retro\.generated_files"):
        load_settings(_write(tmp_path, GOOD + '\n[retro]\ngenerated_files = "ROADMAP.md"\n'))
