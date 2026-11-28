from __future__ import annotations

from pathlib import Path

import pytest

from melam.blueprint.arch import load_architecture
from melam.blueprint.check import check_architecture
from melam.blueprint.model import BlueprintError
from melam.blueprint.paths import contract_ids

BASE = """
[meta]
project = "t"
baseline = "ARCH-1.0"

[[system.node]]
id = "a"
label = "A"
sub = "C01"
kind = "component"
owns = ["melam/a/"]
provides = ["K1"]
definition = "d"

[[system.node]]
id = "b"
label = "B"
kind = "actor"
definition = "d"

[[system.edge]]
from = "a"
to = "b"
label = "x"
kind = "data"
"""


def _load(tmp_path: Path, extra: str = "", base: str = BASE) -> list[str]:
    path = tmp_path / "architecture.toml"
    path.write_text(base + extra, encoding="utf-8", newline="\n")
    arch = load_architecture(path)
    return [str(p) for p in check_architecture(arch, contract_ids={"K1"})]


def test_real_architecture_toml_passes(repo: Path) -> None:
    arch = load_architecture(repo / "blueprint" / "architecture" / "architecture.toml")
    assert check_architecture(arch, contract_ids=contract_ids(repo)) == []
    assert set(arch.views) == {"system", "platform"}
    assert arch.flows and arch.environments


def test_valid_minimal_architecture_has_no_problems(tmp_path: Path) -> None:
    assert _load(tmp_path) == []


def test_component_without_owns_rejected(tmp_path: Path) -> None:
    got = _load(tmp_path, base=BASE.replace('owns = ["melam/a/"]\n', ""))
    assert len(got) == 1 and "owns" in got[0]


def test_component_without_sub_rejected(tmp_path: Path) -> None:
    got = _load(tmp_path, base=BASE.replace('sub = "C01"\n', ""))
    assert len(got) == 1 and "sub" in got[0]


def test_dangling_edge_and_duplicate_node_rejected(tmp_path: Path) -> None:
    extra = (
        '\n[[system.edge]]\nfrom = "a"\nto = "zzz"\nlabel = "x"\nkind = "data"\n'
        '\n[[system.node]]\nid = "b"\nlabel = "B2"\nkind = "actor"\ndefinition = "d"\n'
    )
    got = _load(tmp_path, extra)
    assert any("zzz" in g for g in got)
    assert any("duplicate" in g and "'b'" in g for g in got)


def test_unknown_contract_in_provides_rejected(tmp_path: Path) -> None:
    got = _load(tmp_path, base=BASE.replace('provides = ["K1"]', 'provides = ["K1", "K9"]'))
    assert len(got) == 1 and "K9" in got[0]


def test_flow_step_must_use_lane_ids(tmp_path: Path) -> None:
    extra = (
        '\n[[devops.flow]]\nid = "f"\ntitle = "T"\ntrigger = "t"\noutcome = "o"\n'
        'lanes = [["x", "X"], ["y", "Y"]]\n'
        'steps = [{ from = "x", to = "nope", kind = "call", label = "l" }]\n'
    )
    got = _load(tmp_path, extra)
    assert len(got) == 1 and "nope" in got[0]


@pytest.mark.parametrize("secret", ["https://x.example", "a@b.c", "<site>.atlassian.net",
                                    "000000000000", "ATATTabc", "ghp_abc"])
def test_secret_looking_strings_rejected(tmp_path: Path, secret: str) -> None:
    got = _load(tmp_path, base=BASE.replace('definition = "d"\n\n[[system.node]]',
                                            f'definition = "{secret}"\n\n[[system.node]]'))
    assert len(got) == 1 and "secret" in got[0]


def test_bad_kind_is_a_shape_error(tmp_path: Path) -> None:
    path = tmp_path / "architecture.toml"
    path.write_text(BASE.replace('kind = "actor"', 'kind = "wizard"'), encoding="utf-8")
    arch = load_architecture(path)
    got = [str(p) for p in check_architecture(arch, contract_ids={"K1"})]
    assert len(got) == 1 and "wizard" in got[0]


def test_missing_required_key_raises(tmp_path: Path) -> None:
    path = tmp_path / "architecture.toml"
    path.write_text(BASE.replace('label = "A"\n', ""), encoding="utf-8")
    with pytest.raises(BlueprintError, match="label"):
        load_architecture(path)
