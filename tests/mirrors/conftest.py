"""Shared fixtures for the mirror tests: a fake Atlassian in memory and a tiny fixture repo.

Nothing here opens a socket to Atlassian. The fake plays the part of `send` (it is injected into
the client), and every identity in it is a made-up name under `.invalid` or `.example`.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

SITE = "https://secret-host.example.invalid"
EMAIL = "someone@secret-host.example.invalid"
TOKEN = "-".join(["not", "a", "real", "token"])
ENV = {"JIRA_SITE_URL": SITE, "JIRA_EMAIL": EMAIL, "JIRA_API_TOKEN": TOKEN}

Resp = tuple[int, dict[str, Any]]
Run = Callable[..., int]


class FakeAtlassian:
    """An in-memory Jira + Confluence, just big enough for the mirror. Every call is logged."""

    def __init__(self) -> None:
        self.log: list[tuple[str, str]] = []
        self.bodies: list[tuple[str, str, Any]] = []
        self.space: dict[str, str] | None = None
        self.pages: dict[str, dict[str, Any]] = {}
        self.project: bool = False
        self.project_post_status = 201
        self.issues: dict[str, dict[str, Any]] = {}
        self.links: list[tuple[str, str, str, str]] = []  # (id, type, inwardIssue, outwardIssue)
        self.reverse_links = False  # True: the site reads a POSTed link the other way round
        self.always_wrong = False  # True: every link reads reversed, whichever way it is POSTed
        self.hide_links = False  # True: a link cannot be read back at all
        self._next_link = 1
        self.transitions_posted: list[str] = []
        self.unreachable_on: str | None = None
        self.confluence_down: str | None = None  # "suspended" or "other": every /wiki/ answers 503
        self.restrictions: dict[str, list[str]] = {}  # page id -> accounts allowed to edit
        self._next_page = 1000
        self._next_issue = 1

    # ---- helpers -----------------------------------------------------------------------
    def writes(self) -> list[tuple[str, str]]:
        return [(m, p) for m, p in self.log if m != "GET"]

    def mark(self) -> int:
        return len(self.log)

    def writes_since(self, mark: int) -> list[tuple[str, str]]:
        return [(m, p) for m, p in self.log[mark:] if m != "GET"]

    def _links_of(self, key: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        kind = {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"}
        if self.hide_links:
            return out
        for lid, _t, inw, outw in self.links:
            # normal reading: POST inwardIssue=A, outwardIssue=B means "A is blocked by B"
            blocked, blocker = (outw, inw) if self.reverse_links else (inw, outw)
            if self.always_wrong:
                if key in (blocked, blocker):
                    other = blocker if key == blocked else blocked
                    out.append({"id": lid, "type": kind, "outwardIssue": {"key": other}})
            elif key == blocked:
                out.append({"id": lid, "type": kind, "inwardIssue": {"key": blocker}})
            elif key == blocker:
                out.append({"id": lid, "type": kind, "outwardIssue": {"key": blocked}})
        return out

    def _issue_json(self, key: str) -> dict[str, Any]:
        it = self.issues[key]
        done = it["status_cat"] == "done"
        fields = dict(it["fields"])
        fields["issuelinks"] = self._links_of(key)
        fields["status"] = {
            "name": "Done" if done else "To Do",
            "statusCategory": {"key": "done" if done else "new"},
        }
        return {"id": it["id"], "key": key, "fields": fields}

    # ---- the send callable -------------------------------------------------------------
    def __call__(
        self,
        method: str,
        base: str,
        path: str,
        headers: Any,
        body: dict[str, Any] | None = None,
        **_kw: Any,
    ) -> Resp:
        assert base == SITE
        assert "Authorization" in headers
        self.log.append((method, path))
        self.bodies.append((method, path, body))
        if self.unreachable_on and self.unreachable_on in path:
            from melam.mirrors.http import AtlassianUnreachable

            raise AtlassianUnreachable(method, path, "no reply within 30 seconds", 1)
        split = urllib.parse.urlsplit(path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(split.query).items()}
        p = split.path
        if p.startswith("/wiki/"):
            if self.confluence_down == "suspended":
                return 503, {
                    "errorMessage": "Your Confluence Cloud subscription has been deactivated "
                    "due to inactivity",
                    "errorCode": "SUSPENDED_INACTIVITY",
                }
            if self.confluence_down:
                return 503, {"message": "Service Unavailable"}
            return self._confluence(method, p, q, body)
        return self._jira(method, p, q, body)

    # ---- Confluence --------------------------------------------------------------------
    def _page_json(self, page: dict[str, Any], with_body: bool) -> dict[str, Any]:
        out = {k: v for k, v in page.items() if k != "value"}
        if with_body:
            out["body"] = {"atlas_doc_format": {"value": page["value"]}}
        return out

    def _confluence(self, method: str, p: str, q: dict[str, str], body: Any) -> Resp:
        if p == "/wiki/api/v2/spaces" and method == "GET":
            if self.space and self.space["key"] == q.get("keys"):
                return 200, {"results": [self.space]}
            return 200, {"results": []}
        if p == "/wiki/api/v2/spaces" and method == "POST":
            home = self._new_page(None, body["name"], "")
            self.space = {"id": "100", "key": body["key"], "homepageId": home}
            return 201, dict(self.space)
        m = re.fullmatch(r"/wiki/rest/api/content/(\d+)/restriction/byOperation/update", p)
        if m and method == "GET":
            who = self.restrictions.get(m.group(1), [])
            return 200, {
                "operation": "update",
                "restrictions": {
                    "user": {"results": [{"type": "known", "accountId": a} for a in who]},
                    "group": {"results": []},
                },
            }
        m = re.fullmatch(r"/wiki/rest/api/content/(\d+)/restriction", p)
        if m and method == "PUT":
            entry = body[0]
            assert entry["operation"] == "update"
            self.restrictions[m.group(1)] = [u["accountId"] for u in entry["restrictions"]["user"]]
            return 200, {"results": []}
        if p == "/wiki/api/v2/pages" and method == "GET":
            hits = [pg for pg in self.pages.values() if pg["title"] == q.get("title")]
            return 200, {"results": [self._page_json(h, True) for h in hits]}
        m = re.fullmatch(r"/wiki/api/v2/pages/(\d+)", p)
        if m and method == "GET":
            return 200, self._page_json(self.pages[m.group(1)], True)
        if p == "/wiki/api/v2/pages" and method == "POST":
            pid = self._new_page(body.get("parentId"), body["title"], body["body"]["value"])
            return 200, self._page_json(self.pages[pid], False)
        if m and method == "PUT":
            page = self.pages[m.group(1)]
            if body["version"]["number"] != page["version"]["number"] + 1:
                return 409, {"message": "version conflict"}
            page["version"] = {"number": body["version"]["number"]}
            page["title"] = body["title"]
            page["value"] = body["body"]["value"]
            return 200, self._page_json(page, False)
        return 404, {"message": f"fake: no route {method} {p}"}

    def _new_page(self, parent: str | None, title: str, value: str) -> str:
        self._next_page += 1
        pid = str(self._next_page)
        self.pages[pid] = {
            "id": pid,
            "title": title,
            "parentId": parent,
            "version": {"number": 1},
            "value": value,
        }
        return pid

    # ---- Jira --------------------------------------------------------------------------
    def _jira(self, method: str, p: str, q: dict[str, str], body: Any) -> Resp:
        if p == "/rest/api/3/myself":
            return 200, {"accountId": "acct-1"}
        if p == "/rest/api/3/project" and method == "POST":
            if self.project_post_status < 300:
                self.project = True
                return self.project_post_status, {"id": "10000", "key": body["key"]}
            return self.project_post_status, {"errorMessages": ["not allowed for this login"]}
        if re.fullmatch(r"/rest/api/3/project/[A-Z]+", p):
            if self.project:
                return 200, {"key": p.rsplit("/", 1)[1]}
            return 404, {"errorMessages": ["No project could be found."]}
        if p == "/rest/api/3/issueLinkType":
            return 200, {
                "issueLinkTypes": [
                    {"id": "1", "name": "Relates", "inward": "relates to", "outward": "relates to"},
                    {"id": "2", "name": "Blocks", "inward": "is blocked by", "outward": "blocks"},
                ]
            }
        if p == "/rest/api/3/search/jql":
            wanted = set(re.findall(r'"(melam-[^"]+)"', q.get("jql", "")))
            hits = [
                self._issue_json(k)
                for k, it in self.issues.items()
                if wanted & set(it["fields"]["labels"])
            ]
            return 200, {"issues": hits}
        if p == "/rest/api/3/issue" and method == "POST":
            key = f"MELAM-{self._next_issue}"
            self._next_issue += 1
            f = body["fields"]
            self.issues[key] = {
                "id": str(10000 + self._next_issue),
                "status_cat": "new",
                "fields": {
                    "summary": f["summary"],
                    "labels": list(f["labels"]),
                    "description": f.get("description"),
                    "issuetype": f["issuetype"],
                    "parent": f.get("parent"),
                },
            }
            return 201, {"id": self.issues[key]["id"], "key": key}
        m = re.fullmatch(r"/rest/api/3/issue/([A-Z]+-\d+)", p)
        if m:
            key = m.group(1)
            if key not in self.issues:
                return 404, {"errorMessages": ["Issue does not exist"]}
            if method == "GET":
                return 200, self._issue_json(key)
            if method == "PUT":
                self.issues[key]["fields"].update(body["fields"])
                return 204, {}
        m = re.fullmatch(r"/rest/api/3/issue/([A-Z]+-\d+)/transitions", p)
        if m:
            if method == "GET":
                return 200, {
                    "transitions": [
                        {
                            "id": "11",
                            "name": "Start",
                            "to": {
                                "name": "In Progress",
                                "statusCategory": {"key": "indeterminate"},
                            },
                        },
                        {
                            "id": "41",
                            "name": "Ship it",
                            "to": {"name": "Done", "statusCategory": {"key": "done"}},
                        },
                    ]
                }
            self.transitions_posted.append(body["transition"]["id"])
            if body["transition"]["id"] == "41":
                self.issues[m.group(1)]["status_cat"] = "done"
            return 204, {}
        if p == "/rest/api/3/issueLink" and method == "POST":
            lid = f"L{self._next_link}"
            self._next_link += 1
            self.links.append(
                (lid, body["type"]["name"], body["inwardIssue"]["key"], body["outwardIssue"]["key"])
            )
            return 201, {}
        m = re.fullmatch(r"/rest/api/3/issueLink/(L\d+)", p)
        if m and method == "DELETE":
            self.links = [lk for lk in self.links if lk[0] != m.group(1)]
            return 204, {}
        return 404, {"errorMessages": [f"fake: no route {method} {p}"]}


@pytest.fixture
def fake() -> FakeAtlassian:
    return FakeAtlassian()


WORK = """\
[project]
key = "MELAM"
name = "Melam"

[[wp]]
id = "WP-01"
title = "Base"
stage = 1
needs = []
owns = ["docs/"]
size = "M"
risk = "low"
lane = "main"
ac = ["First thing works", "Second thing works"]

[[wp]]
id = "WP-02"
title = "Second"
stage = 1
needs = ["WP-01", "K1"]
owns = ["a/"]
size = "S"
risk = "high"
lane = "subagent"
ac = ["It does the thing"]

[[wp]]
id = "WP-03"
title = "Third"
stage = 1
needs = ["WP-01"]
owns = ["b/"]
size = "S"
risk = "low"
lane = "subagent"
ac = ["It does another thing"]

[[gate]]
id = "G1"
title = "Inception approved"
kind = "plan"
needs = ["WP-02", "WP-03"]

[[wp]]
id = "WP-04"
title = "Fourth"
stage = 2
needs = ["G1", "K2"]
owns = ["c/"]
size = "L"
risk = "low"
lane = "any"
ac = ["It ships"]
"""

METHOD = """\
---
title: Method
---
# Melam method

Intro with **bold**, *italic* and `code`.

- one
  - nested a
  - nested b
- two
"""


def make_repo(root: Path) -> Path:
    def put(rel: str, text: str) -> None:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    put(
        "melam.toml",
        '[project]\nname = "Melam"\nkey = "MELAM"\nmode = "start"\n\n'
        '[mirrors]\njira_project = "MELAM"\nconfluence_space = "MELAM"\n',
    )
    put("blueprint/work.toml", WORK)
    put("docs/method.md", METHOD)
    put("blueprint/architecture/system.md", "# System\n\nHello system.\n")
    put("blueprint/contracts/K1-files.md", "# K1: files\n\nBody one.\n")
    put("blueprint/contracts/K2-plan.md", "# K2: plan\n\nBody two.\n")
    put("blueprint/components/C01-alpha.md", "# C01 Alpha\n\nAlpha.\n")
    put("blueprint/components/C02-beta.md", "# C02 Beta\n\nBeta.\n")
    events = [
        {
            "ts": "2026-11-23T10:00:00+05:30",
            "id": "WP-01",
            "event": "started",
            "by": "x",
            "ref": "",
            "note": "",
        },
        {
            "ts": "2026-11-23T11:00:00+05:30",
            "id": "WP-01",
            "event": "merged",
            "by": "x",
            "ref": "#1",
            "note": "",
        },
        {
            "ts": "2026-11-23T12:00:00+05:30",
            "id": "WP-02",
            "event": "done",
            "by": "x",
            "ref": "",
            "note": "",
        },
        {
            "ts": "2026-11-23T12:30:00+05:30",
            "id": "WP-03",
            "event": "started",
            "by": "x",
            "ref": "",
            "note": "",
        },
    ]
    put(".melam/events.jsonl", "\n".join(json.dumps(e) for e in events) + "\nnot json\n")
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


@pytest.fixture
def env() -> dict[str, str]:
    return dict(ENV)


class FakeRoadmap:
    """Stands in for the plan engine: returns fixed text and counts the calls."""

    def __init__(self, text: str = "# Melam roadmap\n\nWave 1.\n") -> None:
        self.text = text
        self.calls = 0

    def __call__(self, repo: Path) -> str:
        self.calls += 1
        return self.text


@pytest.fixture
def roadmap() -> FakeRoadmap:
    return FakeRoadmap()


@pytest.fixture
def run(repo: Path, fake: FakeAtlassian, env: dict[str, str], roadmap: FakeRoadmap) -> Run:
    from melam.mirrors import sync

    def _run(*argv: str) -> int:
        return sync.main(["--repo", str(repo), *argv], send=fake, env=dict(env), render=roadmap)

    return _run
