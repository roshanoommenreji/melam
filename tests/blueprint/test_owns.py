from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from bp_helpers import gate_block, wp_block

from melam.blueprint.check import check_work
from melam.blueprint.model import BlueprintError
from melam.blueprint.paths import norm_owns, owns_overlap, path_in_owns
from melam.blueprint.work import load_work


def test_directory_prefix_overlaps_file_inside_it() -> None:
    assert owns_overlap("melam/plan/", "melam/plan/cli.py") == "melam/plan/"
    assert owns_overlap("melam/plan/cli.py", "melam/plan/") == "melam/plan/"
    assert owns_overlap("melam/plan/", "melam/plan/") == "melam/plan/"


def test_file_and_file_with_longer_name_do_not_overlap() -> None:
    assert owns_overlap("melam/cli.py", "melam/cli.pyx") is None
    assert owns_overlap("melam/plan/", "melam/planner/") is None


def test_overlap_ignores_case_and_backslash_rejected() -> None:
    assert owns_overlap("Melam/Plan/", "melam/plan/X.py") == "melam/plan/"
    with pytest.raises(BlueprintError):
        norm_owns("melam\\plan\\")


@pytest.mark.parametrize("bad", ["/etc/x", "C:/x", "a/../b", "", "a\\b"])
def test_norm_owns_rejects_bad_entries(bad: str) -> None:
    with pytest.raises(BlueprintError):
        norm_owns(bad)


def test_path_in_owns() -> None:
    assert path_in_owns("melam/plan/cli.py", ["melam/plan/"])
    assert path_in_owns("MELAM/cli.py", ["melam/cli.py"])
    assert not path_in_owns("melam/cli.pyx", ["melam/cli.py"])
    assert not path_in_owns("melam/planner/x.py", ["melam/plan/"])


FROZEN = ("blueprint/contracts/K1-x.md",)
CONTRACTS = {"K1"}


def _problems(path: Path, *, frozen_active: bool = True) -> list[tuple[str, str]]:
    work = load_work(path)
    found = check_work(work, contract_ids=CONTRACTS, frozen=FROZEN, frozen_active=frozen_active)
    return [(p.code, p.subject) for p in found]


def test_frozen_path_rejected_unless_plan_gate_wp(write_work: Callable[[str], Path]) -> None:
    body = (
        wp_block("WP-01", owns='["blueprint/contracts/"]')
        + wp_block("WP-02", needs='["WP-01"]', owns='["melam/guard/hook.py"]')
        + gate_block("G1", needs='["WP-02"]', kind="plan")
        + wp_block("WP-10", needs='["G1"]', owns='["blueprint/contracts/K1-x.md"]')
        + wp_block("WP-11", needs='["G1"]', owns='["blueprint/BASELINE.lock"]')
        + wp_block("WP-12", needs='["G1"]', owns='["blueprint/architecture/system.md"]')
        + wp_block("WP-13", needs='["G1"]', owns='["melam/guard/"]')
        + wp_block("WP-14", needs='["G1"]', owns='["blueprint/Contracts/"]')
    )
    got = _problems(write_work(body))
    # WP-01 (needed by the plan gate through WP-02) and WP-02 (needed directly) are exempt.
    assert got == [("K1.5", w) for w in ("WP-10", "WP-11", "WP-12", "WP-13", "WP-14")]


def test_new_stage_two_wp_owning_a_frozen_path_is_refused(
    write_work: Callable[[str], Path],
) -> None:
    body = wp_block("WP-30", owns='["blueprint/architecture/"]')
    assert _problems(write_work(body)) == [("K1.5", "WP-30")]


def test_nothing_is_frozen_without_a_lock(write_work: Callable[[str], Path]) -> None:
    body = wp_block("WP-30", owns='["blueprint/architecture/"]')
    assert _problems(write_work(body), frozen_active=False) == []


def test_lock_listed_files_are_frozen(write_work: Callable[[str], Path]) -> None:
    body = wp_block("WP-30", owns='["scripts/dev/install-hooks.sh"]')
    work = load_work(write_work(body))
    found = check_work(
        work, contract_ids=CONTRACTS, frozen=["scripts/dev/install-hooks.sh"], frozen_active=True
    )
    assert [(p.code, p.subject) for p in found] == [("K1.5", "WP-30")]


def test_bad_owns_entry_is_a_problem(write_work: Callable[[str], Path]) -> None:
    body = wp_block("WP-30", owns='["../x", "a\\\\b"]')
    got = _problems(write_work(body))
    assert got == [("K1.4", "WP-30"), ("K1.4", "WP-30")]
