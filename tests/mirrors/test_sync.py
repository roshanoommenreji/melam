"""`melam sync`: ROADMAP, then Jira, then Confluence, all against the in-memory fake."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from melam.guard import lock as guard_lock
from melam.mirrors import push, roadmap, sync

if TYPE_CHECKING:
    from conftest import FakeAtlassian, FakeRoadmap, Run

FLAGS = ["--apply", "--create-space", "--create-project"]
OWNER = "acct-1"  # the fake's /myself


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    )  # fmt: skip
    return done.stdout.strip()


def commit_lock(repo: Path, version: str = "ARCH-1.0") -> str:
    """Make `repo` a git repo whose `main` carries a BASELINE.lock. Returns the commit's hash."""
    if not (repo / ".git").exists():
        _git(repo, "init", "-q", "-b", "main")
    path = repo / "blueprint" / "BASELINE.lock"
    path.write_text(guard_lock.render_lock(version, "2026-11-28", {}), encoding="utf-8")
    _git(repo, "add", "blueprint/BASELINE.lock")
    _git(repo, "commit", "-q", "--no-verify", "-m", "Merge pull request #1 from x/approve")
    return _git(repo, "log", "-1", "--format=%h")


def pages_by_title(fake: FakeAtlassian) -> dict[str, dict[str, Any]]:
    return {p["title"]: p for p in fake.pages.values()}


def test_dry_run_sends_only_get(
    repo: Path,
    fake: FakeAtlassian,
    run: Run,
    roadmap: FakeRoadmap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_lock(repo)  # restrictions are read in a dry run too: still GET only
    assert run(*FLAGS[1:]) == 0  # the create flags without --apply
    assert fake.log
    assert {m for m, _ in fake.log} == {"GET"}
    assert not (repo / "ROADMAP.md").exists()
    assert roadmap.calls == 1
    out = capsys.readouterr().out
    assert "ROADMAP: 1 change pending" in out
    assert "dry run: " in out and "changes pending" in out


def test_dry_run_with_everything_in_place_sends_only_get(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    commit_lock(repo)
    assert run(*FLAGS) == 0
    mark = fake.mark()
    assert run() == 0
    assert fake.log[mark:] and {m for m, _ in fake.log[mark:]} == {"GET"}


def test_second_apply_reports_zero_changes(
    repo: Path,
    fake: FakeAtlassian,
    run: Run,
    roadmap: FakeRoadmap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_lock(repo)
    assert run(*FLAGS) == 0
    first = capsys.readouterr().out
    assert "ROADMAP: written" in first
    assert "applied: 0 changes" not in first
    assert (repo / "ROADMAP.md").read_text(encoding="utf-8") == roadmap.text

    mark = fake.mark()
    assert run("--apply") == 0
    second = capsys.readouterr().out
    assert fake.writes_since(mark) == []  # Jira and Confluence: not one write
    assert "ROADMAP: unchanged" in second
    assert "applied: 0 changes (0 creates, 0 updates, 0 to Done, 0 restricted)" in second


def test_roadmap_skipped_when_plan_engine_missing(
    repo: Path,
    fake: FakeAtlassian,
    env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def no_engine(name: str) -> Any:
        raise ImportError(f"No module named {name!r}")

    monkeypatch.setattr(roadmap, "import_module", no_engine)
    code = sync.main(["--repo", str(repo), *FLAGS], send=fake, env=dict(env))
    assert code == 0
    out = capsys.readouterr().out
    assert "ROADMAP: skipped (plan engine WP-10 not merged yet)" in out
    assert not (repo / "ROADMAP.md").exists()
    assert len(fake.issues) == 7  # the rest of the sync carried on


def test_roadmap_skipped_when_engine_has_another_shape(
    repo: Path,
    fake: FakeAtlassian,
    env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(roadmap, "import_module", lambda name: object())
    assert sync.main(["--repo", str(repo), "--apply"], send=fake, env=dict(env)) == 0
    out = capsys.readouterr().out
    assert "ROADMAP: skipped (plan engine does not match C02/C03)" in out


def test_roadmap_written_only_when_different(
    repo: Path, run: Run, roadmap: FakeRoadmap, capsys: pytest.CaptureFixture[str]
) -> None:
    target = repo / "ROADMAP.md"
    assert run() == 0  # dry run never writes
    assert not target.exists()
    assert "ROADMAP: 1 change pending" in capsys.readouterr().out

    assert run("--apply") == 0
    assert target.read_bytes() == roadmap.text.encode()
    assert "ROADMAP: written" in capsys.readouterr().out

    stamp = target.stat().st_mtime_ns
    assert run("--apply") == 0  # same text: not touched
    assert target.stat().st_mtime_ns == stamp
    assert "ROADMAP: unchanged" in capsys.readouterr().out

    target.write_bytes(roadmap.text.replace("\n", "\r\n").encode())  # CRLF is not a difference
    assert run("--apply") == 0
    assert "ROADMAP: unchanged" in capsys.readouterr().out

    roadmap.text = "# Melam roadmap\n\nWave 2.\n"
    assert run() == 0
    assert target.read_bytes().startswith(b"# Melam roadmap\r\n")  # dry run left it alone
    assert run("--apply") == 0
    assert target.read_bytes() == roadmap.text.encode()
    assert "ROADMAP: written" in capsys.readouterr().out


def test_baseline_page_has_approved_banner_and_owner_only_restriction(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    short = commit_lock(repo)
    assert run(*FLAGS) == 0
    titles = pages_by_title(fake)
    base = titles["Architecture baseline ARCH-1.0"]
    assert "Architecture baseline ARCH-1.0 (proposed)" not in titles
    for name in ("Architecture baseline ARCH-1.0", "System architecture", "K1: files"):
        body = json.loads(titles[name]["value"])
        banner = body["content"][0]
        assert banner["type"] == "panel"
        text = json.dumps(banner)
        assert "Approved" in text and "ARCH-1.0" in text and short in text  # version + record
        assert fake.restrictions[titles[name]["id"]] == [OWNER]  # edits: the owner only
    assert base["id"] in fake.restrictions
    for name in ("Method", "Low-level design", "C01 Alpha"):  # not baseline pages
        assert titles[name]["id"] not in fake.restrictions
        assert "panel" not in titles[name]["value"]
    # the restriction goes through the page restrictions API, once per baseline page
    puts = [p for m, p in fake.log if m == "PUT" and p.endswith("/restriction")]
    assert len(puts) == len(fake.restrictions) == 4  # baseline, System, K1, K2


def test_restriction_is_idempotent_and_repaired_when_lost(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    commit_lock(repo)
    assert run(*FLAGS) == 0
    lost = next(iter(fake.restrictions))
    del fake.restrictions[lost]  # somebody opened one page up in Confluence
    mark = fake.mark()
    assert run("--apply") == 0
    assert fake.writes_since(mark) == [("PUT", f"/wiki/rest/api/content/{lost}/restriction")]
    assert fake.restrictions[lost] == [OWNER]


def test_no_lock_on_main_means_proposed_title_and_no_restriction(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    assert run(*FLAGS) == 0
    assert "Architecture baseline ARCH-1.0 (proposed)" in pages_by_title(fake)
    assert fake.restrictions == {}
    assert "panel" not in "".join(p["value"] for p in fake.pages.values())


def test_baseline_is_retitled_through_its_child(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    assert run(*FLAGS) == 0  # Inception: no lock yet, the page reads "(proposed)"
    old = pages_by_title(fake)["Architecture baseline ARCH-1.0 (proposed)"]["id"]
    count = len(fake.pages)
    commit_lock(repo, "ARCH-1.1")  # an ACR merged: the version moved
    assert run("--apply") == 0
    titles = pages_by_title(fake)
    assert titles["Architecture baseline ARCH-1.1"]["id"] == old  # same page, new title
    assert "Architecture baseline ARCH-1.0 (proposed)" not in titles
    assert len(fake.pages) == count
    assert titles["System architecture"]["parentId"] == old


def test_missing_space_without_flag_is_reported_and_skipped(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.project = True  # the Jira half can go ahead; the space is missing and not asked for
    assert run("--apply", "--create-project") == 0
    out = capsys.readouterr().out
    assert "Confluence space MELAM: missing (run with --create-space --apply)" in out
    assert not [p for _, p in fake.writes() if p.startswith("/wiki/")]
    assert fake.space is None
    assert len(fake.issues) == 7
    assert (repo / "ROADMAP.md").exists()


def test_missing_project_without_flag_is_reported_and_skipped(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("--apply", "--create-space") == 0
    out = capsys.readouterr().out
    assert "Jira project MELAM: missing (run with --create-project --apply)" in out
    assert not [p for _, p in fake.writes() if p.startswith("/rest/")]
    assert fake.issues == {} and len(fake.pages) == 9


def test_run_order_is_roadmap_then_jira_then_confluence(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(*FLAGS) == 0
    out = capsys.readouterr().out
    assert out.index("ROADMAP:") < out.index("Jira project") < out.index("Confluence space")
    first_jira = next(n for n, (_, p) in enumerate(fake.log) if p.startswith("/rest/api/3/project"))
    first_wiki = next(n for n, (_, p) in enumerate(fake.log) if p.startswith("/wiki/"))
    assert first_jira < first_wiki


def test_run_takes_the_namespace_from_the_dispatcher(
    repo: Path, fake: FakeAtlassian, env: dict[str, str], roadmap: FakeRoadmap
) -> None:
    args = argparse.Namespace(command="sync", apply=False, create_space=False, create_project=False)
    code = sync.run(args, repo=repo, send=fake, env=dict(env), render=roadmap)
    assert code == 0 and {m for m, _ in fake.log} == {"GET"}


def test_expected_failure_is_one_line_and_exit_2(
    repo: Path,
    fake: FakeAtlassian,
    roadmap: FakeRoadmap,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (repo / ".env").write_text("JIRA_EMAIL=a@b.invalid\n", encoding="utf-8")
    args = argparse.Namespace(apply=True, create_space=False, create_project=False)
    assert sync.run(args, repo=repo, send=fake, render=roadmap) == 2
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1 and "JIRA_SITE_URL" in err and "b.invalid" not in err
    assert fake.log == [] and roadmap.calls == 0 and not (repo / "ROADMAP.md").exists()


def test_push_is_an_alias_for_sync() -> None:
    assert push.main is sync.main


@pytest.mark.parametrize("module", ["melam.mirrors.sync", "melam.mirrors.push", "melam.mirrors"])
def test_python_dash_m_entries_work(module: str, tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", module, "--help"], capture_output=True, text=True, cwd=tmp_path
    )
    assert done.returncode == 0 and "--create-space" in done.stdout


def test_engine_render_follows_the_c01_c02_interfaces(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stand-in plan engine, shaped as C01 and C02 say, is called in the right order and the
    text it writes to a scratch folder comes back (nothing is written into the repo)."""
    from types import SimpleNamespace

    seen: list[Any] = []

    def write_roadmap(path: Path, result: Any, work: Any, states: Any) -> bool:
        seen.append(("write", result, work, dict(states)))
        path.write_text("# rendered\n", encoding="utf-8")
        return True

    modules = {
        "melam.blueprint.work": SimpleNamespace(load_work=lambda path: ("work", path.name)),
        "melam.blueprint.paths": SimpleNamespace(contract_ids=lambda root: {"K1"}),
        "melam.blueprint.settings": SimpleNamespace(
            load_settings=lambda path: SimpleNamespace(lanes_max=3)
        ),
        "melam.plan.plan": SimpleNamespace(
            compute_plan=lambda work, ids, states, lanes: ("plan", work, sorted(ids), lanes)
        ),
        "melam.plan.roadmap": SimpleNamespace(write_roadmap=write_roadmap),
    }
    monkeypatch.setattr(roadmap, "import_module", lambda name: modules[name])
    assert roadmap.engine_render(repo) == "# rendered\n"
    (_, result, work, states) = seen[0]
    assert work == ("work", "work.toml")
    assert result == ("plan", work, ["K1"], 3)
    assert states["WP-01"] == "merged"
    assert not (repo / "ROADMAP.md").exists()


def test_engine_render_runs_on_the_real_plan_engine(tmp_path: Path) -> None:
    """The bridge matches the engine that exists, not only a stand-in shaped like the design."""
    import shutil

    here = Path(__file__).resolve().parents[2]
    shutil.copytree(here / "blueprint", tmp_path / "blueprint")
    shutil.copy(here / "melam.toml", tmp_path / "melam.toml")
    text = roadmap.engine_render(tmp_path)
    assert text.startswith("# ") and "WP-10" in text


def test_deactivated_confluence_is_skipped_and_jira_goes_ahead(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.confluence_down = "suspended"
    assert run("--apply", "--create-project") == 0
    out = capsys.readouterr().out
    assert "Confluence: skipped (the site's Confluence is deactivated" in out
    assert "Confluence space" not in out
    assert len(fake.issues) == 7
    assert not [p for _, p in fake.writes() if p.startswith("/wiki/")]


def test_deactivated_confluence_dry_run_is_clean(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.confluence_down = "suspended"
    assert run() == 0
    assert "Confluence: skipped" in capsys.readouterr().out
    assert fake.writes() == []


def test_any_other_confluence_503_still_fails(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.confluence_down = "other"
    assert run() == 1
    assert "Looking up the Confluence space: HTTP 503" in capsys.readouterr().err
