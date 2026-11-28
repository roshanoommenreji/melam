"""Jira side of the mirror: the project, one issue per spec, links from `needs`, Done moves."""

from __future__ import annotations

import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import adf, state
from .client import Client, api_error
from .errors import MirrorError
from .plan import IssueSpec

FIELDS = "summary,labels,description,status,issuelinks"
ISSUE = "/rest/api/3/issue"


@dataclass
class IssueOp:
    spec: IssueSpec
    action: str  # create | update | unchanged
    key: str | None = None
    changed: list[str] = field(default_factory=list)
    to_done: bool = False
    linked: set[str] = field(
        default_factory=set
    )  # ids of the needs this issue is already linked to


@dataclass(frozen=True)
class LinkOp:
    need: str
    dependent: str
    exists: bool


@dataclass
class JiraPlan:
    issues: list[IssueOp]
    links: list[LinkOp]


def project_exists(client: Client, key: str) -> bool:
    status, body = client.get(f"/rest/api/3/project/{urllib.parse.quote(key)}")
    if status == 200:
        return True
    if status == 404:
        return False
    raise api_error("Looking up the Jira project", status, body)


def create_project(client: Client, key: str, name: str) -> None:
    """One attempt. A refusal is final: the project is made in the Jira wizard instead."""
    status, body = client.get("/rest/api/3/myself")
    if status != 200:
        raise api_error("Reading the Jira login", status, body)
    status, body = client.post(
        "/rest/api/3/project",
        {
            "key": key,
            "name": name,
            "projectTypeKey": "software",
            "projectTemplateKey": "com.pyxis.greenhopper.jira:gh-simplified-kanban-classic",
            "leadAccountId": body["accountId"],
            "assigneeType": "PROJECT_LEAD",
        },
    )
    if 400 <= status < 500:
        raise MirrorError(
            f"Jira would not create project {key} (HTTP {status}). Create it in the Jira "
            f"project wizard (key {key}, name {name}, Kanban), then run this again.",
            2,
        )
    if status >= 300:
        raise api_error("Creating the Jira project", status, body)


def _discover(
    client: Client, project: str, specs: list[IssueSpec], mapping: dict[str, str]
) -> dict[str, dict[str, Any]]:
    """Existing issues by spec id: the saved map first (it is consistent right after a create),
    then a label search for whatever the map does not know."""
    found: dict[str, dict[str, Any]] = {}
    ids = {s.id for s in specs}
    for sid, key in mapping.items():
        if sid not in ids:
            continue
        status, body = client.get(f"{ISSUE}/{key}?fields={FIELDS}")
        if status == 200:
            found[sid] = body
        elif status != 404:
            raise api_error("Reading a Jira issue", status, body)
    missing = [s for s in specs if s.id not in found]
    labels = {f"melam-{s.id.lower()}": s.id for s in missing}
    names = list(labels)
    for n in range(0, len(names), 40):
        chunk = ", ".join(f'"{name}"' for name in names[n : n + 40])
        jql = urllib.parse.quote(f'project = "{project}" AND labels in ({chunk})')
        status, body = client.get(
            f"/rest/api/3/search/jql?jql={jql}&fields={FIELDS}&maxResults=100"
        )
        if status != 200:
            raise api_error("Searching Jira", status, body)
        for issue in body.get("issues", []):
            for label in issue.get("fields", {}).get("labels", []):
                if label in labels:
                    found.setdefault(labels[label], issue)
    return found


def _link_type_name(client: Client) -> str:
    status, body = client.get("/rest/api/3/issueLinkType")
    if status != 200:
        raise api_error("Reading the Jira link types", status, body)
    types = body.get("issueLinkTypes", [])
    for t in types:
        if t.get("name") == "Blocks":
            return "Blocks"
    for t in types:
        if str(t.get("outward", "")).lower() == "blocks":
            return str(t["name"])
    raise MirrorError("Jira has no link type that reads 'blocks'. Add one, then run this again.")


def plan_jira(
    client: Client, project: str, specs: list[IssueSpec], exists: bool, mapping: dict[str, str]
) -> JiraPlan:
    """Decide create / update / unchanged for each issue and which links are missing. GET only."""
    found = _discover(client, project, specs, mapping) if exists else {}
    by_key = {issue["key"]: sid for sid, issue in found.items()}
    link_type = _link_type_name(client) if exists and any(s.needs for s in specs) else ""
    issues: list[IssueOp] = []
    links: list[LinkOp] = []
    for spec in specs:
        remote = found.get(spec.id)
        if remote is None:
            issues.append(IssueOp(spec, "create", to_done=spec.done))
        else:
            f = remote.get("fields", {})
            changed: list[str] = []
            if f.get("summary") != spec.summary:
                changed.append("summary")
            if set(f.get("labels") or []) != set(spec.labels):
                changed.append("labels")
            if spec.description is not None and adf.canonical(
                f.get("description")
            ) != adf.canonical(spec.description):
                changed.append("description")
            linked = {
                by_key[link["inwardIssue"]["key"]]
                for link in f.get("issuelinks", [])
                if link.get("type", {}).get("name") == link_type
                and link.get("inwardIssue", {}).get("key") in by_key
            }
            done_now = f.get("status", {}).get("statusCategory", {}).get("key") == "done"
            issues.append(
                IssueOp(
                    spec,
                    "update" if changed else "unchanged",
                    key=str(remote["key"]),
                    changed=changed,
                    to_done=spec.done and not done_now,
                    linked=linked,
                )
            )
    by_id = {op.spec.id: op for op in issues}
    for spec in specs:
        for need in spec.needs:
            links.append(LinkOp(need, spec.id, need in by_id[spec.id].linked))
    return JiraPlan(issues, links)


def _fields(spec: IssueSpec, project: str, parent_key: str | None) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "project": {"key": project},
        "issuetype": {"name": spec.kind},
        "summary": spec.summary,
        "labels": spec.labels,
    }
    if spec.description is not None:
        fields["description"] = spec.description
    if parent_key:
        fields["parent"] = {"key": parent_key}
    return fields


def _create_link(
    client: Client, link_type: str, need: str, dependent: str, swapped: bool, what: str
) -> None:
    """Link `need` to `dependent`. Unswapped, the dependent is the inwardIssue ("is blocked by")."""
    inward, outward = (need, dependent) if swapped else (dependent, need)
    status, body = client.post(
        "/rest/api/3/issueLink",
        {
            "type": {"name": link_type},
            "inwardIssue": {"key": inward},
            "outwardIssue": {"key": outward},
        },
    )
    if status not in (200, 201):
        raise api_error(f"Linking {what}", status, body)


def _read_link(client: Client, need: str, dependent: str, link_type: str) -> tuple[str, str]:
    """Read the dependent's links back. Returns ("ok" | "reversed" | "missing", link id)."""
    status, body = client.get(f"{ISSUE}/{dependent}?fields=issuelinks")
    if status != 200:
        raise api_error("Reading back the first link", status, body)
    for link in body.get("fields", {}).get("issuelinks", []):
        if link.get("type", {}).get("name") != link_type:
            continue
        if link.get("inwardIssue", {}).get("key") == need:
            return "ok", str(link.get("id", ""))
        if link.get("outwardIssue", {}).get("key") == need:
            return "reversed", str(link.get("id", ""))
    return "missing", ""


def _first_link(client: Client, link_type: str, need: str, dependent: str, what: str) -> bool:
    """Create the first link and prove its direction. A reversed link is the one just made, so
    it is deleted and made again swapped. Returns whether the swapped form is the right one."""
    _create_link(client, link_type, need, dependent, False, what)
    verdict, link_id = _read_link(client, need, dependent, link_type)
    if verdict == "ok":
        return False
    if verdict == "missing" or not link_id:
        raise MirrorError(
            f"Could not read the first link ({what}) back from Jira, so its direction is "
            "unchecked and nothing more was linked."
        )
    status, body = client.delete(f"/rest/api/3/issueLink/{link_id}")
    if status not in (200, 204):
        raise api_error("Removing the reversed first link", status, body)
    _create_link(client, link_type, need, dependent, True, what)
    verdict, _ = _read_link(client, need, dependent, link_type)
    if verdict != "ok":
        raise MirrorError(
            f"The link direction in Jira could not be settled for {what}: it read wrong both "
            "ways, so nothing more was linked. Check the first link in Jira and report this."
        )
    return True


def apply_jira(
    client: Client,
    project: str,
    plan: JiraPlan,
    map_path: Path,
    out: Callable[[str], None],
) -> tuple[int, int, int]:
    """Carry out the plan. Returns (created, updated, moved to Done)."""
    mapping: dict[str, str] = {k: v for k, v in state.load(map_path).items() if isinstance(v, str)}
    created = updated = moved = 0
    for op in plan.issues:
        spec = op.spec
        if op.action == "create":
            parent = mapping.get(spec.parent_id) if spec.parent_id else None
            status, body = client.post(ISSUE, {"fields": _fields(spec, project, parent)})
            if status != 201:
                raise api_error(f"Creating {spec.id}", status, body)
            op.key = str(body["key"])
            mapping[spec.id] = op.key
            state.save(map_path, dict(mapping))
            created += 1
            out(f"created {spec.kind.lower()}: {spec.id} as {op.key}")
        else:
            assert op.key is not None
            mapping[spec.id] = op.key
            if op.action == "update":
                fields: dict[str, Any] = {}
                if "summary" in op.changed:
                    fields["summary"] = spec.summary
                if "labels" in op.changed:
                    fields["labels"] = spec.labels
                if "description" in op.changed:
                    fields["description"] = spec.description
                status, body = client.put(f"{ISSUE}/{op.key}", {"fields": fields})
                if status not in (200, 204):
                    raise api_error(f"Updating {spec.id}", status, body)
                updated += 1
                out(f"updated issue: {spec.id} ({', '.join(op.changed)})")
    state.save(map_path, dict(mapping))

    todo = [lk for lk in plan.links if not lk.exists]
    if todo:
        link_type = _link_type_name(client)
        swapped = False
        for n, lk in enumerate(todo):
            need_key, dep_key = mapping[lk.need], mapping[lk.dependent]
            what = f"{lk.need} to {lk.dependent}"
            if n == 0:
                swapped = _first_link(client, link_type, need_key, dep_key, what)
                out(f"link direction confirmed: {lk.need} blocks {lk.dependent}")
            else:
                _create_link(client, link_type, need_key, dep_key, swapped, what)
            created += 1
    for op in plan.issues:
        if op.to_done:
            moved += _move_to_done(client, op, mapping, out)
    return created, updated, moved


def _move_to_done(
    client: Client, op: IssueOp, mapping: dict[str, str], out: Callable[[str], None]
) -> int:
    key = mapping[op.spec.id]
    status, body = client.get(f"{ISSUE}/{key}/transitions")
    if status != 200:
        raise api_error(f"Reading the transitions of {op.spec.id}", status, body)
    for t in body.get("transitions", []):
        if t.get("to", {}).get("statusCategory", {}).get("key") == "done":
            status, body = client.post(
                f"{ISSUE}/{key}/transitions", {"transition": {"id": t["id"]}}
            )
            if status not in (200, 204):
                raise api_error(f"Moving {op.spec.id} to Done", status, body)
            out(f"moved to Done: {op.spec.id}")
            return 1
    out(f"no Done transition is available for {op.spec.id}; left as it is")
    return 0
