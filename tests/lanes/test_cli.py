from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest
from lanes_helpers import ev, pr, write_events

from melam.cli import main as melam_main
from melam.lanes import cli, gh
from melam.lanes.__main__ import main as lanes_main
from melam.lanes.model import GhError

DASH = "—"


def ns(root: Path, **kw: object) -> argparse.Namespace:
    return argparse.Namespace(root=root, **kw)


def lanes(root: Path, command: str, *rest: str) -> argparse.Namespace:
    return ns(root, command="lanes", lanes_command=command, lanes_args=list(rest))


@pytest.fixture(autouse=True)
def no_real_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*a: object, **k: object) -> None:
        raise AssertionError("a test called gh for real")

    monkeypatch.setattr(gh.subprocess, "run", refuse)
    monkeypatch.setattr(gh, "available", lambda: False)


def test_brief_wp_writes_file_and_unknown_wp_exits_2(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run_brief(ns(project, command="brief", wp="WP-14")) == 0
    out = capsys.readouterr().out
    path = project / ".melam" / "briefs" / "WP-14.md"
    assert path.is_file() and ".melam/briefs/WP-14.md" in out
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Lane brief: WP-14 ")
    head, _, rest = text.partition("## Contracts\n")
    tail = rest.rpartition("## Definition of Done (lean)")[2]  # K4 quotes it too
    assert len((head + tail).splitlines()) <= 150
    for k in ("K2", "K3", "K4"):
        assert f"# {k}:" in text  # contracts quoted verbatim

    assert cli.run_brief(ns(project, command="brief", wp="WP-99")) == 2
    err = capsys.readouterr().err
    assert "WP-99" in err and "Traceback" not in err
    assert not (project / ".melam" / "briefs" / "WP-99.md").exists()
    # a gate id is not a WP
    assert cli.run_brief(ns(project, command="brief", wp="G1")) == 2


def test_brief_through_the_real_dispatcher(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(project)
    assert melam_main(["brief", "--wp", "WP-15"]) == 0
    assert (project / ".melam" / "briefs" / "WP-15.md").is_file()
    assert melam_main(["brief", "--wp", "WP-98"]) == 2
    assert "WP-98" in capsys.readouterr().err


def test_select_prints_ids_and_rejects_bad_lane_count(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(lanes(project, "select", "--lanes", "2")) == 0
    ids = capsys.readouterr().out.split()
    assert 1 <= len(ids) <= 2 and all(i.startswith("WP-") for i in ids)
    assert cli.run(lanes(project, "select", "--lanes", "9")) == 2
    assert "1 to 8" in capsys.readouterr().err
    assert cli.run(lanes(project, "select", "--bogus")) == 2


def test_report_is_read_only_and_prints_the_event(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events = project / ".melam" / "events.jsonl"
    assert cli.run(lanes(project, "report", f"WP-14: pr-open {DASH} lanes done", "pr: #3",
                         "tests: 40 passed")) == 0
    out = capsys.readouterr().out
    assert '"event": "pr_opened"' in out and '"ref": "#3"' in out and "melam event WP-14" in out
    assert not events.exists()  # nothing appended

    write_events(project, [ev("WP-14", "pr_opened", ref="#3")])
    before = events.read_bytes()
    assert cli.run(lanes(project, "report", f"WP-14: done {DASH} all merged")) == 0
    assert "no event" in capsys.readouterr().out
    assert events.read_bytes() == before

    assert cli.run(lanes(project, "report", "hello")) == 1
    assert "first line must be: <WP-id>: <status>" in capsys.readouterr().err
    assert cli.run(lanes(project, "report", f"WP-98: started {DASH} x")) == 2
    assert events.read_bytes() == before


def test_report_reads_stdin_when_no_text_is_given(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(f"WP-14: started {DASH} go\n"))
    assert cli.run(lanes(project, "report")) == 0
    assert '"event": "started"' in capsys.readouterr().out


def test_order_lists_wps_in_review(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_events(project, [
        ev("WP-14", "pr_opened", ref="#3"),
        ev("WP-15", "pr_opened", ref="#4"),
    ])
    assert cli.run(lanes(project, "order")) == 0
    lines = capsys.readouterr().out.splitlines()
    # WP-15 is low risk and small, WP-14 is high risk and large
    assert lines[0].startswith("1. WP-15") and lines[1].startswith("2. WP-14")
    assert cli.run(lanes(project, "order", "--json")) == 0
    data = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in data["order"]] == ["WP-15", "WP-14"]


def test_card_prints_and_posts(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    this = pr(3, "wp/WP-14-lanes", files=("melam/lanes/a.py",),
              body="## Evidence\nAC1: done\n", checks={"lint": "success"})
    posted: list[tuple[int, str]] = []
    monkeypatch.setattr(gh, "pr_info", lambda n: this)
    monkeypatch.setattr(gh, "open_prs", lambda: [this])
    monkeypatch.setattr(gh, "post_comment", lambda n, body: posted.append((n, body)))

    assert cli.run(lanes(project, "card", "3")) == 0
    out = capsys.readouterr().out
    assert "WP-14" in out and "melam/lanes/a.py" in out and posted == []
    assert cli.run(lanes(project, "card", "3", "--post")) == 0
    assert posted and posted[0][0] == 3 and "WP-14" in posted[0][1]

    other = pr(4, "feature/whatever")
    monkeypatch.setattr(gh, "pr_info", lambda n: other)
    assert cli.run(lanes(project, "card", "4")) == 2
    assert "wp/<WP-id>" in capsys.readouterr().err

    def not_logged_in(n: int) -> None:
        raise GhError("gh is not logged in; run gh auth login")

    monkeypatch.setattr(gh, "pr_info", not_logged_in)
    assert cli.run(lanes(project, "card", "3")) == 2
    assert "gh auth login" in capsys.readouterr().err
    assert cli.run(lanes(project, "card", "abc")) == 2


def test_inbox_without_gh_says_so_in_one_line(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_events(project, [
        ev("WP-14", "pr_opened", ref="#3"),
        ev("WP-15", "blocked", note="which dir?"),
        ev("ACR-004", "acr_opened"),
    ])
    assert cli.run_inbox(ns(project, command="inbox", json=False)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "gh not available" in lines[0] and "events" in lines[0]
    assert lines[1].startswith("1. RED ACR-004")
    assert any("WP-14" in line for line in lines) and any("which dir?" in line for line in lines)

    assert cli.run_inbox(ns(project, command="inbox", json=True)) == 0
    data = json.loads(capsys.readouterr().out)
    assert [i["kind"] for i in data["items"]][:2] == ["acr", "pr"]
    assert "gh not available" in data["note"]


def test_inbox_uses_gh_when_available(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(gh, "available", lambda: True)
    monkeypatch.setattr(gh, "open_prs", lambda: [pr(31, "acr/ACR-009-new", title="new rule")])
    assert cli.run_inbox(ns(project, command="inbox", json=False)) == 0
    out = capsys.readouterr().out
    assert "ACR-009" in out and "gh not available" not in out

    def down() -> None:
        raise GhError("gh is not logged in; run gh auth login")

    monkeypatch.setattr(gh, "open_prs", down)
    assert cli.run_inbox(ns(project, command="inbox", json=False)) == 0
    assert "gh is not logged in" in capsys.readouterr().out


def test_python_dash_m_entry_routes_every_command(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(project)
    assert lanes_main(["brief", "--wp", "WP-14"]) == 0
    assert lanes_main(["select"]) == 0
    assert lanes_main(["order"]) == 0
    assert lanes_main(["inbox"]) == 0
    assert lanes_main(["report", f"WP-14: started {DASH} go"]) == 0
    capsys.readouterr()
    assert lanes_main(["frobnicate"]) == 2
    assert lanes_main([]) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert lanes_main(["brief"]) == 2  # --wp is required here


def test_brief_refuses_when_the_wp_is_already_in_flight(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from melam.lanes import inflight

    (project / ".git").mkdir()
    monkeypatch.setattr(inflight, "_branches", lambda repo: ["main", "wp/WP-14-someone-else"])
    monkeypatch.setattr(inflight, "_prs", lambda repo: [])
    assert cli.run_brief(ns(project, command="brief", wp="WP-14")) == 1
    err = capsys.readouterr().err
    assert err.count(chr(10)) == 1 and "WP-14 is already in flight" in err
