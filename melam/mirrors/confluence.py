"""Confluence side of the mirror: the space, and one page per spec (Confluence REST v2)."""

from __future__ import annotations

import hashlib
import json
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import adf, state
from .client import Client, api_error
from .errors import MirrorError
from .plan import PageSpec

PAGES = "/wiki/api/v2/pages"
BODY_FMT = "body-format=atlas_doc_format"


@dataclass(frozen=True)
class Space:
    id: str
    homepage_id: str


@dataclass
class PageOp:
    spec: PageSpec
    action: str  # create | update | unchanged | skipped
    value: str = ""
    sha: str = ""
    page_id: str | None = None
    version: int = 0
    title: str = ""  # what to write: the homepage keeps the title it already has


@dataclass
class RestrictOp:
    """A baseline page whose edit restriction is to be set (or is already right)."""

    page: PageOp
    action: str  # set | unchanged


class ConfluenceDeactivated(MirrorError):
    """Atlassian answers 503 SUSPENDED...: the Confluence subscription is off, so retrying is
    pointless. `melam sync` skips that half and carries on with Jira."""


def find_space(client: Client, key: str) -> Space | None:
    status, body = client.get(f"/wiki/api/v2/spaces?keys={urllib.parse.quote(key)}")
    if status == 503 and str(body.get("errorCode", "")).startswith("SUSPENDED"):
        raise ConfluenceDeactivated(
            "the site's Confluence is deactivated (Atlassian says: inactivity)"
        )
    if status != 200:
        raise api_error("Looking up the Confluence space", status, body)
    results = body.get("results") or []
    if not results:
        return None
    return Space(str(results[0]["id"]), str(results[0].get("homepageId", "")))


def create_space(client: Client, key: str, name: str) -> Space:
    status, body = client.post("/wiki/api/v2/spaces", {"key": key, "name": name})
    if status not in (200, 201):
        raise api_error("Creating the Confluence space", status, body)
    return Space(str(body["id"]), str(body.get("homepageId", "")))


def _remote_value(page: dict[str, Any]) -> str:
    value = (page.get("body") or {}).get("atlas_doc_format", {}).get("value", "")
    return value if isinstance(value, str) else json.dumps(value)


def _fetch(client: Client, space: Space, spec: PageSpec) -> dict[str, Any] | None:
    if spec.home and space.homepage_id:
        status, body = client.get(f"{PAGES}/{space.homepage_id}?{BODY_FMT}")
        if status == 200:
            return body
        raise api_error("Reading the Confluence homepage", status, body)
    q = f"space-id={space.id}&title={urllib.parse.quote(spec.title)}&{BODY_FMT}"
    status, body = client.get(f"{PAGES}?{q}")
    if status != 200:
        raise api_error("Looking up a Confluence page", status, body)
    results = body.get("results") or []
    return results[0] if results else None


def _via_child(client: Client, space: Space, spec: PageSpec) -> dict[str, Any] | None:
    """The page whose title moved (a new baseline version), found through its child."""
    assert spec.via_child is not None
    q = f"space-id={space.id}&title={urllib.parse.quote(spec.via_child)}"
    status, body = client.get(f"{PAGES}?{q}")
    if status != 200:
        raise api_error("Looking up a Confluence page", status, body)
    results = body.get("results") or []
    parent = results[0].get("parentId") if results else None
    if not parent:
        return None
    status, page = client.get(f"{PAGES}/{parent}?{BODY_FMT}")
    if status == 404:
        return None
    if status != 200:
        raise api_error("Reading a Confluence page", status, page)
    return page


def plan_pages(
    client: Client, space: Space | None, specs: list[PageSpec], saved: dict[str, Any]
) -> list[PageOp]:
    """Decide create / update / unchanged for each page. Sends GET requests only.

    A page found by title must sit under the parent the tree gives it; a clash is an error."""
    ops: list[PageOp] = []
    new_titles: set[str] = set()
    ids: dict[str, str] = {}
    for spec in specs:
        if spec.body is None:
            ops.append(PageOp(spec, "skipped"))
            continue
        value = json.dumps(spec.body, sort_keys=True, separators=(",", ":"))
        sha = hashlib.sha256(value.encode()).hexdigest()
        op = PageOp(spec, "create", value, sha, title=spec.title)
        ops.append(op)
        if space is None or (spec.parent in new_titles):
            new_titles.add(spec.title)
            if space is not None and not spec.home:
                _check_parent(client, space, spec, None, ids)
            continue
        page = _fetch(client, space, spec)
        if page is None and spec.via_child:
            page = _via_child(client, space, spec)
        if page is None:
            new_titles.add(spec.title)
            continue
        if not spec.home:
            _check_parent(client, space, spec, page, ids)
        op.page_id = str(page["id"])
        ids[spec.title] = op.page_id
        op.version = int(page["version"]["number"])
        op.title = str(page["title"]) if spec.home else spec.title
        mine = saved.get("pages", {}).get(spec.title, {})
        same = adf.canonical(_remote_value(page)) == adf.canonical(spec.body)
        untouched = mine.get("sha") == sha and mine.get("version") == op.version
        retitled = not spec.home and page.get("title") != spec.title
        op.action = "unchanged" if (same or untouched) and not retitled else "update"
    return ops


def _check_parent(
    client: Client,
    space: Space,
    spec: PageSpec,
    page: dict[str, Any] | None,
    ids: dict[str, str],
) -> None:
    """A page that already carries this title but hangs under another parent is a clash."""
    if page is None:  # the parent is new, so a page by this title cannot be in the right place
        status, body = client.get(
            f"{PAGES}?space-id={space.id}&title={urllib.parse.quote(spec.title)}"
        )
        if status != 200:
            raise api_error("Looking up a Confluence page", status, body)
        if not body.get("results"):
            return
    else:
        expected = ids.get(spec.parent) if spec.parent else space.homepage_id
        if not expected or str(page.get("parentId", "")) == expected:
            return
    raise MirrorError(
        f"The Confluence page {spec.title!r} already exists under another parent. "
        "Move or rename it in Confluence, then run this again."
    )


def apply_pages(
    client: Client,
    space: Space,
    ops: list[PageOp],
    state_path: Path,
    out: Callable[[str], None],
) -> tuple[int, int]:
    """Carry out the plan. Returns (created, updated)."""
    saved = state.load(state_path)
    pages: dict[str, Any] = saved.setdefault("pages", {})
    ids: dict[str, str] = {}
    created = updated = 0
    for op in ops:
        spec = op.spec
        if op.action == "skipped":
            continue
        if op.action == "create":
            parent = ids[spec.parent] if spec.parent else space.homepage_id
            payload: dict[str, Any] = {
                "spaceId": space.id,
                "status": "current",
                "title": spec.title,
                "body": {"representation": "atlas_doc_format", "value": op.value},
            }
            if parent:
                payload["parentId"] = parent
            status, body = client.post(PAGES, payload)
            if status not in (200, 201):
                raise api_error(f"Creating the page {spec.title!r}", status, body)
            op.page_id = str(body["id"])
            op.version = int((body.get("version") or {}).get("number", 1))
            created += 1
            out(f"created page: {spec.title}")
        elif op.action == "update":
            assert op.page_id is not None
            version = op.version + 1
            status, body = client.put(
                f"{PAGES}/{op.page_id}",
                {
                    "id": op.page_id,
                    "status": "current",
                    "title": op.title,
                    "body": {"representation": "atlas_doc_format", "value": op.value},
                    "version": {"number": version, "message": "melam mirror"},
                },
            )
            if status not in (200, 201):
                raise api_error(f"Updating the page {spec.title!r}", status, body)
            op.version = int((body.get("version") or {}).get("number", version))
            updated += 1
            out(f"updated page: {spec.title}")
        assert op.page_id is not None
        ids[spec.title] = op.page_id
        pages[spec.title] = {"id": op.page_id, "version": op.version, "sha": op.sha}
        state.save(state_path, saved)
    return created, updated


# ---- who may edit the baseline pages (Confluence REST v1: the v2 API has no restrictions) ----

CONTENT = "/wiki/rest/api/content"


def owner_account(client: Client) -> str:
    """The account the credentials belong to: the owner who alone may edit a baseline page."""
    status, body = client.get("/rest/api/3/myself")
    if status != 200 or not body.get("accountId"):
        raise api_error("Looking up the owner account", status, body)
    return str(body["accountId"])


def _only_owner(client: Client, page_id: str, owner: str) -> bool:
    status, body = client.get(f"{CONTENT}/{page_id}/restriction/byOperation/update")
    if status != 200:
        raise api_error("Reading a page's edit restriction", status, body)
    found = body.get("restrictions") or {}
    users = {str(u.get("accountId", "")) for u in (found.get("user") or {}).get("results", [])}
    groups = (found.get("group") or {}).get("results", [])
    return users == {owner} and not groups


def plan_restrictions(client: Client, ops: list[PageOp], owner: str) -> list[RestrictOp]:
    """For each baseline page: is its edit restriction already the owner alone? GET only."""
    out: list[RestrictOp] = []
    for op in ops:
        if not op.spec.restrict or op.action == "skipped":
            continue
        known = op.page_id is not None
        same = known and _only_owner(client, str(op.page_id), owner)
        out.append(RestrictOp(op, "unchanged" if same else "set"))
    return out


def apply_restrictions(
    client: Client, rops: list[RestrictOp], owner: str, out: Callable[[str], None]
) -> int:
    """Restrict editing to the owner on each page that is not yet. Returns how many were set."""
    done = 0
    for rop in rops:
        if rop.action != "set":
            continue
        page_id = rop.page.page_id
        assert page_id is not None
        status, body = client.put(
            f"{CONTENT}/{page_id}/restriction",
            [
                {
                    "operation": "update",
                    "restrictions": {
                        "user": [{"type": "known", "accountId": owner}],
                        "group": [],
                    },
                }
            ],
        )
        if status not in (200, 201):
            raise api_error(f"Restricting the page {rop.page.spec.title!r}", status, body)
        done += 1
        out(f"restricted page to the owner: {rop.page.spec.title}")
    return done
