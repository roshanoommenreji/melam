"""The `melam` dispatcher (C10, K6): routing, stubs, exit codes. No handler logic is run."""

from __future__ import annotations

import argparse
import subprocess
import sys
import textwrap
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from melam import cli

# argv -> (module, attr, expected args attributes) for every K6 command and the wiring table.
ROUTES: list[tuple[list[str], str, str, dict[str, Any]]] = [
    (["check"], "melam.blueprint.cli", "run", {"command": "check"}),
    (["plan"], "melam.plan.cli", "run",
     {"command": "plan", "json": False, "lanes": None, "write": False}),
    (["plan", "--json", "--lanes", "3", "--write"], "melam.plan.cli", "run",
     {"json": True, "lanes": 3, "write": True}),
    (["event", "WP-07", "started"], "melam.events.cli", "run",
     {"command": "event", "id": "WP-07", "event": "started", "by": "coordinator", "ref": "",
      "note": ""}),
    (["event", "WP-07", "pr_opened", "--by", "lane:x", "--ref", "#12", "--note", "n"],
     "melam.events.cli", "run", {"by": "lane:x", "ref": "#12", "note": "n"}),
    (["status", "--json"], "melam.events.cli", "run", {"command": "status", "json": True}),
    (["retro", "--json", "--write"], "melam.retro.cli", "run", {"json": True, "write": True}),
    (["acr", "new", "my-slug"], "melam.acr.cli", "run",
     {"command": "acr", "acr_command": "new", "slug": "my-slug", "kind": "minor"}),
    (["acr", "new", "s", "--kind", "major"], "melam.acr.cli", "run", {"kind": "major"}),
    (["sync"], "melam.mirrors.sync", "run",
     {"apply": False, "create_space": False, "create_project": False}),
    (["sync", "--apply", "--create-space", "--create-project"], "melam.mirrors.sync", "run",
     {"apply": True, "create_space": True, "create_project": True}),
    (["brief"], "melam.brief.build", "run", {"wp": None}),
    (["brief", "--wp", "WP-07"], "melam.lanes.cli", "run_brief", {"wp": "WP-07"}),
    (["lanes", "select"], "melam.lanes.cli", "run", {"lanes_command": "select"}),
    (["inbox", "--json"], "melam.lanes.cli", "run_inbox", {"json": True}),
    (["graph", "impact", "WP-07", "--json"], "melam.graph.cli", "run",
     {"graph_command": "impact", "node": "WP-07", "json": True}),
    (["adopt", "--repo", "x"], "melam.adopt.cli", "run", {"repo": "x"}),
]


def fake_module(monkeypatch: pytest.MonkeyPatch, name: str, attr: str, seen: list[Any]) -> None:
    module = ModuleType(name)

    def handler(args: Any) -> int:
        seen.append(args)
        return 0

    setattr(module, attr, handler)
    monkeypatch.setitem(sys.modules, name, module)


@pytest.mark.parametrize(("argv", "module", "attr", "expected"), ROUTES)
def test_every_k6_command_is_routed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: list[str], module: str, attr: str,
    expected: dict[str, Any],
) -> None:
    (tmp_path / "melam.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    seen: list[Any] = []
    fake_module(monkeypatch, module, attr, seen)
    assert cli.main(argv) == 0
    assert len(seen) == 1
    for key, value in expected.items():
        assert getattr(seen[0], key) == value, key


def test_arch_routes_to_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    module = ModuleType("melam.guard.__main__")
    module.main = lambda argv: calls.append(list(argv)) or 0  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "melam.guard.__main__", module)
    assert cli.main(["arch", "status"]) == 0
    assert cli.main(["arch", "lock", "--version", "ARCH-1.2"]) == 0
    assert cli.main(["arch", "verify", "--base", "origin/main"]) == 0
    assert calls == [["status"], ["lock", "--version", "ARCH-1.2"],
                     ["verify", "--base", "origin/main"]]


def test_arch_needs_a_known_action(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["arch"]) == 2
    assert cli.main(["arch", "nope"]) == 2
    assert len(capsys.readouterr().err.strip().splitlines()) == 2


@pytest.mark.parametrize(
    ("argv", "owner"),
    [(["sync"], "WP-12"), (["event", "WP-01", "started"], "WP-13"), (["status"], "WP-13"),
     (["retro"], "WP-13"), (["acr", "new", "x"], "WP-11"), (["brief"], "WP-15"),
     (["lanes", "order"], "WP-14"), (["inbox"], "WP-14"), (["graph", "build"], "Stage 3"),
     (["adopt"], "Stage 3")],
)
def test_unbuilt_command_exits_2_with_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str],
    owner: str,
) -> None:
    for name in ("melam.mirrors.sync", "melam.events.cli", "melam.retro.cli", "melam.acr.cli",
                 "melam.brief.build", "melam.lanes.cli", "melam.graph.cli", "melam.adopt.cli"):
        monkeypatch.setitem(sys.modules, name, None)  # as if the module were absent
    assert cli.main(argv) == 2
    err = capsys.readouterr().err
    assert err == f"melam {argv[0]}: not built yet ({owner})\n"


def test_unknown_command_exits_2_with_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["frobnicate"]) == 2
    assert capsys.readouterr().err == "melam: unknown command 'frobnicate'; try melam --help\n"


def test_no_command_and_bad_argument_are_usage_errors(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 2
    assert cli.main(["plan", "--lanes", "x"]) == 2
    assert all(len(line.splitlines()) == 1 for line in capsys.readouterr().err.strip().split("\n"))


def test_help_exits_0(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--help"]) == 0
    assert cli.main(["plan", "--help"]) == 0
    assert "usage: melam" in capsys.readouterr().out


def test_melam_error_prints_one_line_and_its_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "melam.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    module = ModuleType("melam.plan.cli")

    def boom(args: Any) -> int:
        raise cli.MelamError("something is wrong; do this", 1)

    module.run = boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "melam.plan.cli", module)
    assert cli.main(["plan"]) == 1
    assert capsys.readouterr().err == "melam: something is wrong; do this\n"


def test_unexpected_exception_has_no_traceback_unless_debug(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "melam.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    module = ModuleType("melam.plan.cli")

    def boom(args: Any) -> int:
        raise KeyError("secret-detail")

    module.run = boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "melam.plan.cli", module)
    monkeypatch.delenv("MELAM_DEBUG", raising=False)
    assert cli.main(["plan"]) == 2
    err = capsys.readouterr().err
    assert err == "melam: internal error (KeyError); set MELAM_DEBUG=1 for details\n"
    monkeypatch.setenv("MELAM_DEBUG", "1")
    assert cli.main(["plan"]) == 2
    assert "Traceback" in capsys.readouterr().err


def test_broken_pipe_exits_0(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "melam.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    module = ModuleType("melam.plan.cli")

    def pipe(args: Any) -> int:
        raise BrokenPipeError

    module.run = pipe  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "melam.plan.cli", module)
    monkeypatch.setattr(cli, "_silence_stdout", lambda: None)
    assert cli.main(["plan"]) == 0


def test_handler_exit_codes_are_clamped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "melam.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    for returned, expected in ((None, 0), (7, 1), (2, 2)):
        module = ModuleType("melam.plan.cli")
        module.run = lambda args, r=returned: r  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "melam.plan.cli", module)
        assert cli.main(["plan"]) == expected


def test_outside_a_project_is_an_environment_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "find_project_root", lambda start: None)
    assert cli.main(["check"]) == 2
    assert capsys.readouterr().err.startswith("melam: not inside a Melam project")


def test_redact_hides_token_email_and_site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIRA_API_TOKEN", "tok-123456")
    monkeypatch.setenv("JIRA_EMAIL", "a.b@example.org")
    monkeypatch.setenv("JIRA_SITE_URL", "https://host.example")
    out = cli.redact("x tok-123456 a.b@example.org https://host.example y")
    assert out == "x <redacted> <redacted> <redacted> y"


def test_import_cli_reads_no_env(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("JIRA_API_TOKEN=nope\n", encoding="utf-8")
    script = textwrap.dedent(
        """
        import sys
        hits = []
        def hook(event, args):
            if event == "open" and str(args[0]).replace("\\\\", "/").endswith(".env"):
                hits.append(("open", str(args[0])))
            if event in ("subprocess.Popen", "socket.connect", "socket.getaddrinfo"):
                hits.append((event, ""))
        sys.addaudithook(hook)
        import melam.cli
        print(hits)
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def test_python_dash_m_melam_matches_console_script() -> None:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-m", "melam", "frobnicate"], cwd=root, capture_output=True, text=True,
        check=False,
    )
    assert result.returncode == 2
    assert result.stderr == "melam: unknown command 'frobnicate'; try melam --help\n"
    plan = subprocess.run(
        [sys.executable, "-m", "melam", "plan", "--json"], cwd=root, capture_output=True,
        text=True, check=False,
    )
    assert plan.returncode == 0 and '"critical_path"' in plan.stdout


def test_pyproject_declares_the_console_script() -> None:
    import tomllib
    root = Path(__file__).resolve().parents[2]
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["scripts"] == {"melam": "melam.cli:main"}
    assert data["project"]["dependencies"] == []


def test_build_parser_is_an_argparse_parser() -> None:
    assert isinstance(cli.build_parser(), argparse.ArgumentParser)
