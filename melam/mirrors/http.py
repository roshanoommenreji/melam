"""One request to Atlassian, with a time limit and a plain failure when nothing answers.

Ported from the Kaval project's atlassian_http.py. Stdlib only. The login is only ever a header
passed on.

* Every wait is limited to TIMEOUT seconds (env MELAM_ATLASSIAN_TIMEOUT).
* A GET with no answer is tried three times, pausing RETRY_WAIT then three times that
  (env MELAM_ATLASSIAN_RETRY_WAIT). A write is never repeated: it may already have landed.
* No answer raises AtlassianUnreachable, naming the method and path and nothing else.
* A redirect is never followed (urllib would pass the login on): AtlassianRedirected.
* Any other answer, whatever its status, is returned as (status, body).
"""

from __future__ import annotations

import http.client
import json
import math
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import IO, Any, Protocol

from .errors import MirrorConfigError, MirrorError

TIMEOUT = 30.0
RETRY_WAIT = 1.0
READ_TRIES = 3
_NO_ANSWER = (OSError, http.client.HTTPException)
_REDIRECTS = (301, 302, 303, 307, 308)


Payload = dict[str, Any] | list[Any]  # a JSON request body


class Send(Protocol):
    """What the client needs: the real `send`, or a fake in a test."""

    def __call__(
        self,
        method: str,
        base: str,
        path: str,
        headers: Mapping[str, str],
        body: Payload | None = None,
    ) -> tuple[int, dict[str, Any]]: ...


class AtlassianUnreachable(MirrorError):
    """Nothing came back: timed out, refused, dropped, or the reply broke off."""

    exit_code = 2

    def __init__(self, method: str, path: str, what: str, tries: int) -> None:
        self.method, self.path, self.what, self.tries = method, path, what, tries
        message = f"{method} {path}: no answer from Atlassian ({what})"
        if method == "GET":
            message += f", tried {tries} times" if tries > 1 else ""
        else:
            message += (
                ". Not repeated: it may already have gone through, so look before running it again"
            )
        super().__init__(message)


class AtlassianRedirected(MirrorError):
    """Atlassian answered with a redirect. It is never followed: the login would go with it."""

    exit_code = 2

    def __init__(self, method: str, path: str, status: int) -> None:
        self.method, self.path, self.status = method, path, status
        message = (
            f"{method} {path}: Atlassian answered with a redirect (HTTP {status}). "
            "It was not followed, so the login stays on this site."
        )
        if method != "GET":
            message += (
                " The request may already have gone through, so look before running it again."
            )
        super().__init__(message + " If the site has moved, update JIRA_SITE_URL in .env.")


def _seconds(name: str, default: float, *, above_zero: bool) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and (value > 0 if above_zero else value >= 0)):
        needs = "a number of seconds above zero" if above_zero else "a number of seconds"
        raise MirrorConfigError(f"{name} must be {needs}.")
    return value


def _what(exc: BaseException, limit: float) -> str:
    """The failure in plain words, with nothing about the request in it (a TLS error can name
    the host, so it is reduced to its kind)."""
    reason: object = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, TimeoutError):
        return f"no reply within {limit:g} seconds"
    if isinstance(reason, ssl.SSLError):
        return "TLS error"
    if isinstance(reason, str):
        return reason
    return f"{type(reason).__name__}: {reason}"


def _parse(raw: bytes) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {"raw": raw.decode(errors="replace")[:800]}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


class _NeverFollow(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


_OPENER = urllib.request.build_opener(_NeverFollow)


def _once(request: urllib.request.Request, limit: float) -> tuple[int, dict[str, Any]]:
    try:
        with _OPENER.open(request, timeout=limit) as resp:
            return int(resp.status), _parse(resp.read())
    except urllib.error.HTTPError as exc:
        try:
            if exc.code in _REDIRECTS:
                return exc.code, {}
            try:
                raw = exc.read()
            except _NO_ANSWER:
                raw = b""
            return exc.code, _parse(raw)
        finally:
            exc.close()


def send(
    method: str,
    base: str,
    path: str,
    headers: Mapping[str, str],
    body: Payload | None = None,
    *,
    timeout: float | None = None,
    retry_wait: float | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, dict[str, Any]]:
    """Make one request. `path` is what follows the site address and is all a message shows."""
    limit = (
        timeout
        if timeout is not None
        else _seconds("MELAM_ATLASSIAN_TIMEOUT", TIMEOUT, above_zero=True)
    )
    pause = (
        retry_wait
        if retry_wait is not None
        else _seconds("MELAM_ATLASSIAN_RETRY_WAIT", RETRY_WAIT, above_zero=False)
    )
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        f"{base}{path}", data=data, headers=dict(headers), method=method
    )
    tries = READ_TRIES if method == "GET" else 1
    attempt = 0
    while True:
        attempt += 1
        try:
            status, parsed = _once(request, limit)
        except _NO_ANSWER as exc:
            what = _what(exc, limit)
            if attempt >= tries:
                raise AtlassianUnreachable(method, path, what, tries) from None
            print(
                f"{method} {path}: no answer ({what}); trying again ({attempt + 1} of {tries})",
                file=sys.stderr,
            )
            sleep(pause * 3 ** (attempt - 1))
            continue
        if status in _REDIRECTS:
            raise AtlassianRedirected(method, path, status)
        return status, parsed
