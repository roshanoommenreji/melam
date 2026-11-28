from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from bp_helpers import gate_block, wp_block

from melam.blueprint.check import check_work
from melam.blueprint.model import BlueprintError
from melam.blueprint.paths import contract_ids
from melam.blueprint.work import line_index, load_work

CONTRACTS = {"K1", "K2"}


def codes(problems: list) -> list[str]:  # type: ignore[type-arg]
    return [p.code for p in problems]


def test_loads_valid_work_toml(write_work: Callable[[str], Path]) -> None:
    path = write_work(wp_block("WP-01") + wp_block("WP-02", needs='["WP-01", "K1"]')
                      + gate_block("G1", needs='["WP-02"]'))
    work = load_work(path)
    assert work.project.key == "TST"
    assert [w.id for w in work.wps] == ["WP-01", "WP-02"]
    assert work.wps[1].needs == ("WP-01", "K1")
    assert work.gates[0].kind == "checkpoint"
    assert check_work(work, contract_ids=CONTRACTS, frozen=()) == []


def test_loads_the_real_work_toml(repo: Path) -> None:
    work = load_work(repo / "blueprint" / "work.toml")
    assert len(work.wps) >= 17
    assert {g.id for g in work.gates} >= {"G1", "G2"}


def test_duplicate_id_across_wp_and_gate_rejected(write_work: Callable[[str], Path]) -> None:
    work = load_work(write_work(wp_block("WP-01") + gate_block("G1", needs='["WP-01"]')
                                + wp_block("WP-01", owns='["src/b/"]')))
    problems = check_work(work, contract_ids=CONTRACTS, frozen=())
    assert any(p.code == "K1.1" and p.subject == "WP-01" for p in problems)


def test_bad_id_pattern_is_a_shape_error(write_work: Callable[[str], Path]) -> None:
    with pytest.raises(BlueprintError, match="WP-1"):
        load_work(write_work(wp_block("WP-1")))


def test_unknown_need_rejected_but_contract_id_with_file_accepted(
    write_work: Callable[[str], Path],
) -> None:
    work = load_work(write_work(wp_block("WP-01", needs='["K1", "K9", "WP-77"]')))
    problems = check_work(work, contract_ids=CONTRACTS, frozen=())
    messages = [p.message for p in problems if p.code == "K1.2"]
    assert len(messages) == 2
    assert any("K9" in m for m in messages) and any("WP-77" in m for m in messages)
    assert not any("K1'" in m or "'K1" in m for m in messages)


def test_cycle_reported_with_members(write_work: Callable[[str], Path]) -> None:
    work = load_work(write_work(
        wp_block("WP-01", needs='["WP-03"]') + wp_block("WP-02", needs='["WP-01"]',
                                                       owns='["src/b/"]')
        + wp_block("WP-03", needs='["WP-02"]', owns='["src/c/"]')
        + wp_block("WP-04", owns='["src/d/"]')
    ))
    problems = [p for p in check_work(work, contract_ids=CONTRACTS, frozen=())
                if p.code == "K1.3"]
    assert len(problems) == 1
    assert "WP-01, WP-02, WP-03" in problems[0].message
    assert "WP-04" not in problems[0].message


def test_gate_with_size_rejected(write_work: Callable[[str], Path]) -> None:
    work = load_work(write_work(
        wp_block("WP-01") + gate_block("G1", needs='["WP-01"]', extra='size = "S"\n')
    ))
    problems = check_work(work, contract_ids=CONTRACTS, frozen=())
    assert [(p.code, p.subject) for p in problems] == [("K1.7", "G1")]


def test_wp_without_ac_rejected(write_work: Callable[[str], Path]) -> None:
    work = load_work(write_work(wp_block("WP-01", ac="[]")))
    assert codes(check_work(work, contract_ids=CONTRACTS, frozen=())) == ["K1.8"]


def test_status_key_rejected(write_work: Callable[[str], Path]) -> None:
    work = load_work(write_work(wp_block("WP-01", extra='status = "done"\n')))
    problems = check_work(work, contract_ids=CONTRACTS, frozen=())
    assert [(p.code, p.subject) for p in problems] == [("K1.9", "WP-01")]


def test_invalid_toml_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "work.toml"
    path.write_text("[project\nkey = 1\n", encoding="utf-8")
    with pytest.raises(BlueprintError, match=r"work\.toml.*line 1") as info:
        load_work(path)
    assert info.value.code == 1


def test_missing_file_is_an_environment_error(tmp_path: Path) -> None:
    with pytest.raises(BlueprintError) as info:
        load_work(tmp_path / "work.toml")
    assert info.value.code == 2


def test_wrong_enum_is_a_shape_error(write_work: Callable[[str], Path]) -> None:
    body = wp_block("WP-01").replace('size = "S"', 'size = "XL"')
    with pytest.raises(BlueprintError, match="size"):
        load_work(write_work(body))


def test_line_index_gives_the_id_line(write_work: Callable[[str], Path]) -> None:
    path = write_work(wp_block("WP-01") + gate_block("G1", needs='["WP-01"]'))
    index = line_index(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[index["WP-01"] - 1] == 'id = "WP-01"'
    assert lines[index["G1"] - 1] == 'id = "G1"'


def test_real_work_toml_passes_every_check(repo: Path) -> None:
    work = load_work(repo / "blueprint" / "work.toml")
    problems = check_work(work, contract_ids=contract_ids(repo), frozen=())
    assert problems == []
