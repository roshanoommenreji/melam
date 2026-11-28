"""Escaping and the fail-closed safety check shared by every renderer."""

from __future__ import annotations

import re
from collections.abc import Iterable

_UNSAFE = ("://", "@", ".atlassian")
_LABEL_WIDTH = 40


class RenderError(Exception):
    """A view cannot be drawn: an unknown kind, a dangling edge or an unsafe string."""


def check_safe(text: str) -> str:
    """Return `text`, or raise when it holds an address, an email or a site name.

    `$JIRA_SITE_URL` as a literal is fine. Rendering fails closed rather than drawing a secret.
    """
    for mark in _UNSAFE:
        if mark in text:
            raise RenderError(
                f"refusing to draw a string containing '{mark}'; write $JIRA_SITE_URL instead"
            )
    return text


def check_all_safe(texts: Iterable[str]) -> None:
    for text in texts:
        check_safe(text)


def _entities(word: str) -> str:
    return word.replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")


def escape_label(text: str) -> str:
    """Escape for a double-quoted Mermaid label and wrap lines over 40 characters with <br/>."""
    check_safe(text)
    lines: list[str] = []
    current = ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > _LABEL_WIDTH:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    lines.append(current)
    return "<br/>".join(_entities(line) for line in lines)


def escape_message(text: str) -> str:
    """Escape a sequence-diagram message: `#` and `;` would end or change the line."""
    check_safe(text)
    return text.translate({ord("#"): "#35;", ord(";"): "#59;"})


_BAD_ID = re.compile(r"[^A-Za-z0-9_]")
_RESERVED = {"end", "graph", "subgraph", "flowchart", "class", "classdef", "style", "click",
             "default", "direction", "linkstyle", "participant"}


def mermaid_id(node_id: str) -> str:
    """`WP-07` becomes `WP_07`, `sys:c01-blueprint` becomes `sys_c01_blueprint`."""
    clean = _BAD_ID.sub("_", node_id)
    if not clean or clean[0].isdigit() or clean.lower() in _RESERVED:
        clean = "n_" + clean
    return clean
