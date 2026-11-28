from __future__ import annotations

import builtins
import importlib
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from melam.mirrors.env import load_env
from melam.mirrors.errors import MirrorConfigError
from melam.mirrors.http import AtlassianRedirected, AtlassianUnreachable, send

HEADERS = {"Authorization": "Basic Zm9vOmJhcg==", "Accept": "application/json"}


def test_load_env_strips_bom_and_needs_three_keys(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_bytes(
        b"\xef\xbb\xbf# a comment\n\nJIRA_SITE_URL=https://x.example.invalid\n"
        b'JIRA_EMAIL = a@b.invalid\nexport JIRA_API_TOKEN="tok-123"\nOTHER=1\n'
    )
    got = load_env(env)
    assert got["JIRA_SITE_URL"] == "https://x.example.invalid"  # BOM did not glue to the key
    assert got["JIRA_EMAIL"] == "a@b.invalid"
    assert got["JIRA_API_TOKEN"] == "tok-123"

    env.write_text("JIRA_SITE_URL=https://x.example.invalid\nJIRA_EMAIL=a@b.invalid\n")
    with pytest.raises(MirrorConfigError) as err:
        load_env(env)
    assert "JIRA_API_TOKEN" in str(err.value)
    assert "x.example.invalid" not in str(err.value)
    assert err.value.exit_code == 2

    with pytest.raises(MirrorConfigError):
        load_env(tmp_path / "missing.env")


def test_load_env_never_at_import(monkeypatch: pytest.MonkeyPatch) -> None:
    touched: list[str] = []
    real_open = builtins.open
    real_read_text = Path.read_text

    def spy_open(file: Any, *a: Any, **k: Any) -> Any:
        touched.append(str(file))
        return real_open(file, *a, **k)

    def spy_read_text(self: Path, *a: Any, **k: Any) -> str:
        touched.append(str(self))
        return real_read_text(self, *a, **k)

    saved = {n: m for n, m in sys.modules.items() if n.startswith("melam.mirrors")}
    for name in saved:
        del sys.modules[name]
    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(Path, "read_text", spy_read_text)
    try:
        importlib.import_module("melam.mirrors.push")
    finally:
        monkeypatch.undo()
        for name in [n for n in sys.modules if n.startswith("melam.mirrors")]:
            del sys.modules[name]
        sys.modules.update(saved)  # other tests keep the module objects they imported
    assert not [t for t in touched if t.endswith(".env")]


# ---- real sockets, but only on 127.0.0.1 --------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    seen: list[tuple[str, str, str | None]] = []
    mode = "redirect"

    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        type(self).seen.append((self.command, self.path, self.headers.get("Authorization")))
        if type(self).mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            time.sleep(1.0)  # never answers within the client's limit

    do_GET = do_POST = _handle

    def log_message(self, *a: Any) -> None:
        pass


@contextmanager
def _server(mode: str) -> Iterator[tuple[str, type[_Handler]]]:
    handler = type("H", (_Handler,), {"seen": [], "mode": mode})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}", handler
    finally:
        srv.shutdown()
        srv.server_close()


def test_redirect_is_never_followed() -> None:
    with _server("redirect") as (base, handler):
        with pytest.raises(AtlassianRedirected) as err:
            send("GET", base, "/rest/x", HEADERS, timeout=2.0)
        with pytest.raises(AtlassianRedirected):
            send("POST", base, "/rest/y", HEADERS, {"a": 1}, timeout=2.0)
    msg = str(err.value)
    assert "GET /rest/x" in msg and "302" in msg
    assert "127.0.0.1" not in msg and "elsewhere" not in msg
    assert [(m, p) for m, p, _ in handler.seen] == [("GET", "/rest/x"), ("POST", "/rest/y")]


def test_write_never_repeated_on_timeout() -> None:
    with _server("silent") as (base, handler):
        with pytest.raises(AtlassianUnreachable) as err:
            send("POST", base, "/rest/api/3/issue", HEADERS, {"a": 1}, timeout=0.2, retry_wait=0)
        assert len(handler.seen) == 1
        assert "127.0.0.1" not in str(err.value) and "Basic" not in str(err.value)
        assert "Not repeated" in str(err.value)
        handler.seen.clear()
        waits: list[float] = []
        with pytest.raises(AtlassianUnreachable):
            send("GET", base, "/rest/x", HEADERS, timeout=0.2, retry_wait=1, sleep=waits.append)
        assert len(handler.seen) == 3  # a read is tried three times
        assert waits == [1, 3]
