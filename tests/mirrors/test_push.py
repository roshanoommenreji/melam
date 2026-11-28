from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from melam.mirrors import push
from melam.mirrors.client import Client
from melam.mirrors.errors import MirrorError

if TYPE_CHECKING:
    from conftest import FakeAtlassian, Run

FLAGS = ["--apply", "--create-space", "--create-project"]


def test_dry_run_sends_only_get(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run() == 0
    assert fake.log
    assert {m for m, _ in fake.log} == {"GET"}
    out = capsys.readouterr().out
    assert "Confluence space MELAM: missing (run with --create-space --apply)" in out
    assert "pages: 9 create, 0 update, 0 unchanged, 3 skipped (source missing: " in out
    assert "Jira project MELAM: missing (run with --create-project --apply)" in out
    assert "epics: 2 create" in out and "stories: 4 create" in out and "tasks: 1 create" in out
    assert "links: 5 create" in out and "to Done: 2" in out


def test_dry_run_flags_without_apply_still_write_nothing(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    assert run("--create-space", "--create-project") == 0
    assert fake.writes() == []


def test_apply_creates_then_second_apply_is_noop(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(*FLAGS) == 0
    first = capsys.readouterr().out
    assert "pages: 8 create, 1 update, 0 unchanged, 3 skipped" in first  # homepage exists
    assert len(fake.pages) == 9  # the homepage was there; eight pages were created
    assert len(fake.issues) == 7
    assert len(fake.links) == 5
    assert fake.project and fake.space is not None
    done = {k for k, i in fake.issues.items() if i["status_cat"] == "done"}
    assert len(done) == 2
    mapping = (repo / ".melam" / "jira-map.json").read_text(encoding="utf-8")
    assert "WP-01" in mapping and "stage-1" in mapping and "G1" in mapping
    # the homepage got the README substitute, children sit under their parents
    titles = {p["title"]: p for p in fake.pages.values()}
    assert (
        titles["System architecture"]["parentId"]
        == titles["Architecture baseline ARCH-1.0 (proposed)"]["id"]
    )
    assert titles["Method"]["parentId"] == fake.space["homepageId"]  # type: ignore[index]

    mark = fake.mark()
    assert run("--apply") == 0
    second = capsys.readouterr().out
    assert fake.writes_since(mark) == []
    assert "pages: 0 create, 0 update, 9 unchanged" in second
    assert "stories: 0 create, 0 update" in second
    assert "links: 0 create" in second and "to Done: 0" in second
    assert "applied: 0 changes (0 creates, 0 updates, 0 to Done, 0 restricted)" in second

    # a changed source and a changed title are the only updates
    (repo / "docs" / "method.md").write_text("# Melam method\n\nNew text.\n", encoding="utf-8")
    work = repo / "blueprint" / "work.toml"
    work.write_text(work.read_text().replace('"Third"', '"Third renamed"'), encoding="utf-8")
    mark = fake.mark()
    assert run("--apply") == 0
    third = capsys.readouterr().out
    assert "pages: 0 create, 1 update, 8 unchanged" in third
    assert "stories: 0 create, 1 update" in third
    assert "applied: 2 changes (0 creates, 2 updates, 0 to Done, 0 restricted)" in third
    assert {m for m, _ in fake.writes_since(mark)} == {"PUT"}


def test_second_apply_survives_a_lost_map_file(repo: Path, fake: FakeAtlassian, run: Run) -> None:
    assert run(*FLAGS) == 0
    (repo / ".melam" / "jira-map.json").unlink()
    mark = fake.mark()
    assert run("--apply") == 0
    assert len(fake.issues) == 7  # found again by label, never duplicated
    assert fake.writes_since(mark) == []


def test_link_direction_self_corrects_on_first_link(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.reverse_links = True  # the first orientation reads reversed; the swapped one is right
    assert run(*FLAGS) == 0
    deletes = [(m, p) for m, p in fake.log if m == "DELETE"]
    assert len(deletes) == 1  # only the one link just created, and only once
    assert len(fake.links) == 5
    posts = [b for m, p, b in fake.bodies if p == "/rest/api/3/issueLink" and m == "POST"]
    assert len(posts) == 6  # five links and the one recreated
    assert posts[0]["inwardIssue"] == posts[1]["outwardIssue"]
    assert posts[0]["outwardIssue"] == posts[1]["inwardIssue"]
    # every dependent now reads "is blocked by" its need, so the swap was kept for the rest
    entries = [e for key in fake.issues for e in fake._links_of(key) if "inwardIssue" in e]
    assert len(entries) == 5
    assert "direction confirmed" in capsys.readouterr().out


def test_link_direction_aborts_when_still_wrong_after_swap(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.always_wrong = True
    assert run(*FLAGS) == 1
    assert len([1 for m, _ in fake.log if m == "DELETE"]) == 1
    posts = [p for m, p in fake.log if m == "POST" and p == "/rest/api/3/issueLink"]
    assert len(posts) == 2  # tried both ways, then stopped
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1
    assert "direction" in err


def test_link_unreadable_aborts(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.hide_links = True
    assert run(*FLAGS) == 1
    assert len(fake.links) == 1 and not [1 for m, _ in fake.log if m == "DELETE"]
    assert len(capsys.readouterr().err.strip().splitlines()) == 1


def test_gate_task_is_parented_under_its_highest_stage_epic(
    repo: Path, fake: FakeAtlassian, run: Run
) -> None:
    assert run(*FLAGS) == 0
    by_summary = {i["fields"]["summary"]: (k, i) for k, i in fake.issues.items()}
    epic1 = by_summary["Stage 1 — Inception"][0]
    gate = by_summary["G1 Inception approved"][1]
    assert gate["fields"]["parent"] == {"key": epic1}


def test_done_transition_uses_done_category(repo: Path, fake: FakeAtlassian, run: Run) -> None:
    assert run(*FLAGS) == 0
    assert fake.transitions_posted == ["41", "41"]  # "Ship it", not the first one listed


def test_missing_project_without_flag_reports_and_writes_nothing(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("--apply") == 0
    assert fake.writes() == []
    out = capsys.readouterr().out
    assert "Jira project MELAM: missing (run with --create-project --apply)" in out
    assert "Confluence space MELAM: missing (run with --create-space --apply)" in out


def test_project_create_refused_exits_2_with_one_line(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.project_post_status = 403
    assert run("--apply", "--create-project") == 2
    assert [m for m, p in fake.writes() if p == "/rest/api/3/project"] == ["POST"]  # tried once
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1 and "wizard" in err and "MELAM" in err


def test_output_never_contains_host_or_token(
    repo: Path,
    fake: FakeAtlassian,
    run: Run,
    env: dict[str, str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(*FLAGS) == 0
    fake.unreachable_on = "/rest/api/3/project/"
    assert run("--apply") == 2
    fake.unreachable_on = None
    fake.project_post_status = 400
    fake.project = False
    assert run("--apply", "--create-project") == 2
    captured = capsys.readouterr()
    text = captured.out + captured.err
    for secret in (*env.values(), "secret-host"):
        assert secret not in text
    assert "no answer from Atlassian" in captured.err


def test_missing_env_key_exits_2(
    repo: Path, fake: FakeAtlassian, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".env").write_text("JIRA_EMAIL=a@b.invalid\n", encoding="utf-8")
    assert push.main(["--repo", str(repo)], send=fake) == 2
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1 and "JIRA_SITE_URL" in err and "b.invalid" not in err
    assert fake.log == []


def test_client_read_only_refuses_writes(fake: FakeAtlassian, env: dict[str, str]) -> None:
    client = Client(
        env["JIRA_SITE_URL"], env["JIRA_EMAIL"], env["JIRA_API_TOKEN"], send=fake, read_only=True
    )
    assert client.get("/rest/api/3/myself")[0] == 200
    with pytest.raises(MirrorError):
        client.post("/rest/api/3/issue", {})
    assert re.fullmatch(r"<Client.*>", repr(client)) and env["JIRA_API_TOKEN"] not in repr(client)
