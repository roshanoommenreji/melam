"""A small Atlassian client: paths only, the site address is assembled in here."""

from __future__ import annotations

from base64 import b64encode
from typing import Any

from .errors import MirrorError
from .http import Payload, Send
from .http import send as default_send


class Client:
    """get/post/put against one site. Returns (status, body) and never raises on an HTTP status.

    `send` is injectable so tests run without sockets. With `read_only` a non-GET is a bug in
    the caller and raises, which is how a dry run is held to GET requests only."""

    def __init__(
        self,
        site: str,
        email: str,
        token: str,
        send: Send = default_send,
        *,
        read_only: bool = False,
    ) -> None:
        self._site = site.rstrip("/")
        auth = b64encode(f"{email}:{token}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {auth}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self._send = send
        self.read_only = read_only

    def __repr__(self) -> str:
        return f"<Client read_only={self.read_only}>"

    def request(
        self, method: str, path: str, body: Payload | None = None
    ) -> tuple[int, dict[str, Any]]:
        if not path.startswith("/"):
            raise ValueError("a path starts with /")
        if self.read_only and method != "GET":
            raise MirrorError(f"internal error: {method} {path} attempted in a read-only run")
        return self._send(method, self._site, path, self._headers, body)

    def get(self, path: str) -> tuple[int, dict[str, Any]]:
        return self.request("GET", path)

    def post(self, path: str, body: Payload) -> tuple[int, dict[str, Any]]:
        return self.request("POST", path, body)

    def delete(self, path: str) -> tuple[int, dict[str, Any]]:
        return self.request("DELETE", path)

    def put(self, path: str, body: Payload) -> tuple[int, dict[str, Any]]:
        return self.request("PUT", path, body)


def api_error(what: str, status: int, body: dict[str, Any]) -> MirrorError:
    """One plain line for an unexpected status. Only Atlassian's own message is quoted."""
    if status in (401, 403):
        return MirrorError(
            f"{what}: Atlassian refused the login (HTTP {status}). "
            "Check JIRA_EMAIL and JIRA_API_TOKEN in .env.",
            2,
        )
    parts: list[str] = [str(m) for m in body.get("errorMessages", [])]
    errors = body.get("errors")
    if isinstance(errors, dict):
        parts += [f"{k}: {v}" for k, v in errors.items()]
    if body.get("message"):
        parts.append(str(body["message"]))
    detail = "; ".join(parts)[:200]
    return MirrorError(f"{what}: HTTP {status}" + (f" ({detail})" if detail else ""))
