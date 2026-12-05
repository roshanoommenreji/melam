"""WP-26: the low-parallelism warning (pilot finding 4)."""

from __future__ import annotations

import argparse

import pytest
from plan_helpers import CONTRACTS, gate, work, wp

from melam.plan.cli import run
from melam.plan.parallelism import parallelism_warning
from melam.plan.plan import compute_plan


def thalam():
    # G1 > WP-08 > WP-02 > WP-04 > WP-05 > WP-06 > G2 > WP-07, with only WP-03 beside WP-08.
    return work(
        gate("G1", []),
        wp("WP-03", ["G1"]), wp("WP-08", ["G1"]),
        wp("WP-02", ["WP-08"]), wp("WP-04", ["WP-02"]), wp("WP-05", ["WP-04"]),
        wp("WP-06", ["WP-05"]), gate("G2", ["WP-06", "WP-03"]), wp("WP-07", ["G2"]),
    )


def test_thalam_serial_plan_warns_and_names_path() -> None:
    w = thalam()
    line = parallelism_warning(compute_plan(w, CONTRACTS, {}, lanes_max=4), w)
    assert line is not None
    assert "\n" not in line
    assert "G1 > WP-08 > WP-02 > WP-04 > WP-05 > WP-06 > G2 > WP-07" in line


def test_wide_plan_does_not_warn() -> None:
    w = work(wp("WP-01"), wp("WP-02"), wp("WP-03"))
    assert parallelism_warning(compute_plan(w, CONTRACTS, {}, lanes_max=4), w) is None




def test_cli_prints_warning_exit_unchanged_json_untouched(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:  # type: ignore[no-untyped-def]
    w = thalam()
    monkeypatch.setattr("melam.plan.cli.load_work", lambda _p: w)
    monkeypatch.setattr("melam.plan.cli.contract_ids", lambda _r: CONTRACTS)
    monkeypatch.setattr("melam.plan.cli.read_states", lambda _r: ({}, 0))
    (tmp_path / "blueprint").mkdir()
    ns = argparse.Namespace(root=tmp_path, lanes=4, write=False, json=False)
    assert run(ns) == 0
    out = capsys.readouterr().out
    assert sum(1 for ln in out.splitlines() if ln.startswith("warning:")) == 1
    ns.json = True
    assert run(ns) == 0
    assert "warning" not in capsys.readouterr().out
