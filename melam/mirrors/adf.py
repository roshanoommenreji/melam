"""Markdown to Atlassian Document Format (ADF), a focused converter for Melam's own documents.

Supports headings, paragraphs, bold/italic/strike/inline code, links, fenced code (language
kept, mermaid stays a code block), tables, nested bullet/ordered/task lists, blockquotes and
rules. A leading YAML or TOML front matter block is dropped. An empty text node is never emitted:
an empty table cell becomes an empty paragraph.

`canonical()` reduces an ADF tree to a comparable string that ignores ids and task state, so a
mirror can tell "changed" from "stored back in a slightly different shape".
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

Node = dict[str, Any]

_NS = uuid.UUID("6f1c2a52-4d7e-4b3a-9a53-1c0de0a5e0a1")

# ---- small constructors -----------------------------------------------------------------


def text(value: str, marks: list[Node] | None = None) -> Node:
    node: Node = {"type": "text", "text": value}
    if marks:
        node["marks"] = marks
    return node


def paragraph(*nodes: Node) -> Node:
    return {"type": "paragraph", "content": list(nodes)}


def heading(level: int, value: str) -> Node:
    return {"type": "heading", "attrs": {"level": level}, "content": [text(value)]}


def doc(content: list[Node]) -> Node:
    return {"type": "doc", "version": 1, "content": content or [paragraph()]}


def _local_id(*parts: str) -> str:
    return str(uuid.uuid5(_NS, "\x1f".join(parts)))


def task_list(items: list[str], seed: str = "") -> Node:
    """An ADF taskList of unticked items. Ids are derived from the text, so the same input
    always gives the same document (a rerun then finds nothing to change)."""
    return {
        "type": "taskList",
        "attrs": {"localId": _local_id(seed, "list", *items)},
        "content": [
            {
                "type": "taskItem",
                "attrs": {"localId": _local_id(seed, str(n), item), "state": "TODO"},
                "content": [text(item)] if item else [],
            }
            for n, item in enumerate(items)
        ],
    }


# ---- inline -----------------------------------------------------------------------------

_INLINE = re.compile(
    r"(?P<br> {2,}\n|\\\n)"
    r"|\\(?P<esc>[\\`*_{}\[\]()#+\-.!|>~])"
    r"|(?P<ticks>`+)(?P<code>(?s:.+?))(?<!`)(?P=ticks)(?!`)"
    r"|!\[(?P<alt>[^\]]*)\]\([^)]*\)"
    r"|\[(?P<ltext>(?:[^\[\]]|\[[^\]]*\])+)\]\((?P<href>[^)\s]*)(?:\s+\"[^\"]*\")?\)"
    r"|(?P<bm>\*\*|__)(?=\S)(?P<bold>(?s:.+?))(?<=\S)(?P=bm)"
    r"|~~(?=\S)(?P<strike>(?s:.+?))(?<=\S)~~"
    r"|\*(?=[^\s*])(?P<ital1>(?s:.+?))(?<=[^\s*])\*(?!\*)"
    r"|(?<![A-Za-z0-9_])_(?=[^\s_])(?P<ital2>(?s:.+?))(?<=[^\s_])_(?![A-Za-z0-9_])"
)
_SAFE_HREF = re.compile(r"(?i)^(https?://|mailto:)\S+$")


def _plain(s: str, marks: list[Node]) -> list[Node]:
    s = s.replace("\n", " ")
    return [text(s, list(marks))] if s else []


def _inline(s: str, marks: list[Node]) -> list[Node]:
    out: list[Node] = []
    pos = 0
    for m in _INLINE.finditer(s):
        out += _plain(s[pos : m.start()], marks)
        pos = m.end()
        if m.group("br") is not None:
            out.append({"type": "hardBreak"})
        elif m.group("esc") is not None:
            out += _plain(m.group("esc"), marks)
        elif m.group("code") is not None:
            code = m.group("code").replace("\n", " ")
            if len(code) > 2 and code[0] == code[-1] == " ":
                code = code[1:-1]
            # `code` combines with a link and nothing else in ADF
            keep = [mk for mk in marks if mk["type"] == "link"]
            out += _plain(code, [*keep, {"type": "code"}])
        elif m.group("alt") is not None:
            out += _plain(m.group("alt"), marks)
        elif m.group("ltext") is not None:
            href = m.group("href")
            link = [{"type": "link", "attrs": {"href": href}}] if _SAFE_HREF.match(href) else []
            out += _inline(m.group("ltext"), [*marks, *link])
        elif m.group("bold") is not None:
            out += _inline(m.group("bold"), [*marks, {"type": "strong"}])
        elif m.group("strike") is not None:
            out += _inline(m.group("strike"), [*marks, {"type": "strike"}])
        else:
            inner = m.group("ital1") or m.group("ital2")
            out += _inline(inner, [*marks, {"type": "em"}])
    out += _plain(s[pos:], marks)
    return _merge(out)


def _merge(nodes: list[Node]) -> list[Node]:
    merged: list[Node] = []
    for n in nodes:
        prev = merged[-1] if merged else None
        if (
            prev
            and n["type"] == "text"
            and prev["type"] == "text"
            and prev.get("marks") == n.get("marks")
        ):
            prev["text"] += n["text"]
        else:
            merged.append(n)
    return merged


def inline(s: str) -> list[Node]:
    return _inline(s.strip(), [])


def _para(s: str) -> Node:
    return {"type": "paragraph", "content": inline(s)}


# ---- blocks -----------------------------------------------------------------------------

_FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`]*)")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*$")
_RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])(?:\s+(.*))?$")
_TASK = re.compile(r"^\[( |x|X)\]\s+(.*)$")
_SEP = re.compile(r"^:?-+:?$")
_FRONT = re.compile(r"\A(---|\+\+\+)[ \t]*\n(.*?)\n\1[ \t]*(?:\n|\Z)", re.S)


def strip_front_matter(md: str) -> str:
    md = md.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    m = _FRONT.match(md)
    if m and re.match(r"^[A-Za-z_][\w-]*\s*[:=]", m.group(2).lstrip()):
        return md[m.end() :]
    return md


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _starts_block(line: str) -> bool:
    s = line.lstrip()
    return bool(
        _FENCE.match(line)
        or _HEADING.match(line)
        or _RULE.match(line)
        or s.startswith((">", "|"))
        or _LIST.match(line)
    )


def _split_row(line: str) -> list[str]:
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells: list[str] = []
    cur: list[str] = []
    in_code = False
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and s[i + 1 : i + 2] == "|":
            cur.append("|")
            i += 2
            continue
        if c == "`":
            in_code = not in_code
        if c == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _table(rows: list[list[str]]) -> Node:
    if len(rows) > 1 and all(_SEP.match(c) for c in rows[1] if c) and rows[1]:
        header, body = rows[0], rows[2:]
    else:
        header, body = rows[0], rows[1:]
    width = max(len(header), *(len(r) for r in body)) if body else len(header)

    def row(cells: list[str], kind: str) -> Node:
        cells = [*cells, *[""] * (width - len(cells))]
        return {
            "type": "tableRow",
            "content": [{"type": kind, "content": [_para(c)]} for c in cells],
        }

    return {
        "type": "table",
        "attrs": {"isNumberColumnEnabled": False, "layout": "default"},
        "content": [row(header, "tableHeader"), *[row(r, "tableCell") for r in body]],
    }


def _flat_text(node: Node) -> str:
    if node.get("type") == "text":
        return str(node["text"])
    return " ".join(t for t in (_flat_text(c) for c in node.get("content", [])) if t)


def _coerce(blocks: list[Node], allowed: set[str]) -> list[Node]:
    """Fit blocks into a container that allows only some types (a quote or a list item)."""
    out: list[Node] = []
    for b in blocks:
        kind = b["type"]
        if kind in allowed:
            out.append(b)
        elif kind == "heading":
            bold = [{"type": "strong"}]
            out.append(
                {
                    "type": "paragraph",
                    "content": [
                        text(t["text"], bold) if "marks" not in t else t
                        for t in b.get("content", [])
                    ],
                }
            )
        elif kind == "blockquote":
            out += _coerce(b["content"], allowed)
        elif kind == "table":
            for r in b["content"]:
                cells = [_flat_text(c) for c in r["content"]]
                out.append(_para(" | ".join(cells)))
    return out


def _list(lines: list[str], i: int) -> tuple[Node, int]:
    first = _LIST.match(lines[i])
    assert first is not None
    base = len(first.group(1))
    ordered = first.group(2)[0].isdigit()
    start = int(first.group(2)[:-1]) if ordered else 1
    items: list[tuple[str, list[Node]]] = []
    n = len(lines)
    while i < n:
        m = _LIST.match(lines[i])
        if not m or len(m.group(1)) != base or m.group(2)[0].isdigit() != ordered:
            break
        head = (m.group(3) or "").strip()
        body: list[str] = []
        j = i + 1
        while j < n:
            line = lines[j]
            if not line.strip():
                k = j
                while k < n and not lines[k].strip():
                    k += 1
                if k < n and _indent(lines[k]) > base:
                    body.extend(lines[j:k])
                    j = k
                    continue
                break
            if _indent(line) > base:
                body.append(line)
                j += 1
            elif not body and not _starts_block(line) and _indent(line) == base:
                head += " " + line.strip()  # a lazily continued first paragraph
                j += 1
            else:
                break
        pad = min((_indent(b) for b in body if b.strip()), default=0)
        inner = parse_blocks([head, *[b[pad:] for b in body]] if head else [b[pad:] for b in body])
        items.append((head, inner))
        i = j
    tasks = [_TASK.match(h) for h, _ in items]
    if not ordered and all(tasks) and all(len(b) == 1 for _, b in items):
        listing: Node = {
            "type": "taskList",
            "attrs": {"localId": _local_id("md", *[h for h, _ in items])},
            "content": [
                {
                    "type": "taskItem",
                    "attrs": {
                        "localId": _local_id("md", str(k), t.group(2)),
                        "state": "DONE" if t.group(1) in "xX" else "TODO",
                    },
                    "content": inline(t.group(2)),
                }
                for k, t in enumerate(tasks)
                if t
            ],
        }
        return listing, i
    allowed = {"paragraph", "bulletList", "orderedList", "codeBlock", "taskList"}
    content: list[Node] = []
    for _, blocks in items:
        fit = _coerce(blocks, allowed)
        if not fit or fit[0]["type"] != "paragraph":
            fit.insert(0, {"type": "paragraph", "content": []})
        content.append({"type": "listItem", "content": fit})
    node: Node = {"type": "orderedList" if ordered else "bulletList", "content": content}
    if ordered and start != 1:
        node["attrs"] = {"order": start}
    return node, i


def parse_blocks(lines: list[str]) -> list[Node]:
    out: list[Node] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = _FENCE.match(line)
        if fence:
            marker, lang, pad = fence.group(2), fence.group(3), len(fence.group(1))
            i += 1
            code: list[str] = []
            while i < n and not (
                lines[i].strip().startswith(marker[0] * len(marker))
                and not lines[i].strip().strip(marker[0])
            ):
                code.append(lines[i][pad:] if lines[i][:pad].strip() == "" else lines[i])
                i += 1
            i += 1
            block: Node = {"type": "codeBlock"}
            if lang:
                block["attrs"] = {"language": lang}
            if "\n".join(code):
                block["content"] = [text("\n".join(code))]
            out.append(block)
            continue
        h = _HEADING.match(line)
        if h:
            title = re.sub(r"\s+#+$", "", h.group(2))
            content = inline(title)
            if content:
                out.append(
                    {"type": "heading", "attrs": {"level": len(h.group(1))}, "content": content}
                )
            i += 1
            continue
        if _RULE.match(line):
            out.append({"type": "rule"})
            i += 1
            continue
        if line.lstrip().startswith("|"):
            rows: list[list[str]] = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append(_split_row(lines[i]))
                i += 1
            out.append(_table(rows))
            continue
        if line.lstrip().startswith(">"):
            quoted: list[str] = []
            while i < n and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner = _coerce(
                parse_blocks(quoted), {"paragraph", "bulletList", "orderedList", "codeBlock"}
            )
            out.append({"type": "blockquote", "content": inner or [paragraph()]})
            continue
        if _LIST.match(line):
            node, i = _list(lines, i)
            out.append(node)
            continue
        para = [line.strip() if not line.endswith("  ") else line.lstrip()]
        i += 1
        while i < n and lines[i].strip() and not _starts_block(lines[i]):
            para.append(lines[i].lstrip())
            i += 1
        content = inline("\n".join(para))
        if content:
            out.append({"type": "paragraph", "content": content})
    return out


def md_to_adf(md: str) -> Node:
    """A whole ADF document from Markdown (front matter dropped)."""
    lines = [ln.expandtabs(4) for ln in strip_front_matter(md).split("\n")]
    return doc(parse_blocks(lines))


# ---- comparing --------------------------------------------------------------------------

_KEEP_ATTRS = {"heading": ("level",), "codeBlock": ("language",), "orderedList": ("order",)}


def _canon(node: Node) -> Any:
    kind = node.get("type")
    if kind == "text":
        marks = sorted(
            (m["type"], (m.get("attrs") or {}).get("href", "")) for m in node.get("marks", [])
        )
        return ["text", node.get("text", ""), marks]
    attrs = node.get("attrs") or {}
    keep = {k: attrs[k] for k in _KEEP_ATTRS.get(str(kind), ()) if k in attrs}
    if kind == "orderedList" and keep.get("order") == 1:
        keep = {}
    kids: list[Any] = []
    for child in node.get("content", []):
        c = _canon(child)
        if kids and c[0] == "text" and kids[-1][0] == "text" and kids[-1][2] == c[2]:
            kids[-1][1] += c[1]
        else:
            kids.append(c)
    return [kind, keep, kids]


def canonical(value: Node | str | None) -> str:
    """A string that is equal for two documents that read the same (ids and task state ignored)."""
    if value is None or value == "":
        return ""
    node: Node = json.loads(value) if isinstance(value, str) else value
    return json.dumps(_canon(node), sort_keys=True, separators=(",", ":"))
