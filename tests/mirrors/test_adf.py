from __future__ import annotations

from typing import Any

from melam.mirrors import adf


def _find(node: Any, kind: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == kind:
            found.append(node)
        for child in node.get("content", []):
            found.extend(_find(child, kind))
    return found


def _no_empty_text(node: Any) -> bool:
    return all(t.get("text") for t in _find(node, "text"))


def test_adf_nested_lists() -> None:
    doc = adf.md_to_adf("- one\n  - nested a\n  - nested b\n    1. deep\n- two\n")
    (outer,) = doc["content"]
    assert outer["type"] == "bulletList"
    assert len(outer["content"]) == 2
    first = outer["content"][0]
    assert first["content"][0]["type"] == "paragraph"
    inner = first["content"][1]
    assert inner["type"] == "bulletList"
    assert len(inner["content"]) == 2
    deep = inner["content"][1]["content"][1]
    assert deep["type"] == "orderedList"
    assert deep["content"][0]["content"][0]["content"][0]["text"] == "deep"


def test_adf_empty_table_cell_has_no_empty_text() -> None:
    doc = adf.md_to_adf("| a | b |\n|---|---|\n| x |  |\n|  | y |\n")
    (table,) = doc["content"]
    rows = table["content"]
    assert [r["content"][0]["type"] for r in rows] == ["tableHeader", "tableCell", "tableCell"]
    empty = rows[1]["content"][1]["content"][0]
    assert empty["type"] == "paragraph"
    assert not empty.get("content")
    assert _no_empty_text(doc)


def test_adf_strips_front_matter() -> None:
    doc = adf.md_to_adf("---\ntitle: X\ntags: [a]\n---\n# Head\n\ntext\n")
    kinds = [n["type"] for n in doc["content"]]
    assert kinds == ["heading", "paragraph"]
    toml = adf.md_to_adf('+++\nname = "x"\n+++\nhello\n')
    assert [n["type"] for n in toml["content"]] == ["paragraph"]
    rule = adf.md_to_adf("---\n\nafter\n")
    assert rule["content"][0]["type"] == "rule"


def test_adf_blocks_and_marks() -> None:
    md = (
        "# T\n\nA **bold** and *it* and `code` and [site](https://example.invalid/x) "
        "and [rel](other.md).\n\n```mermaid\ngraph TD\n```\n\n> quote\n\n---\n\n"
        "1. a\n2. b\n"
    )
    doc = adf.md_to_adf(md)
    kinds = [n["type"] for n in doc["content"]]
    assert kinds == ["heading", "paragraph", "codeBlock", "blockquote", "rule", "orderedList"]
    code = doc["content"][2]
    assert code["attrs"]["language"] == "mermaid"
    marks = {m["type"] for t in _find(doc["content"][1], "text") for m in t.get("marks", [])}
    assert marks == {"strong", "em", "code", "link"}
    texts = [t["text"] for t in _find(doc["content"][1], "text")]
    assert "and rel." in "".join(texts)  # a relative link keeps its text, without the link
    assert _no_empty_text(doc)


def test_adf_task_list_is_deterministic() -> None:
    one = adf.task_list(["a", "b"])
    two = adf.task_list(["a", "b"])
    assert one == two
    assert one["type"] == "taskList"
    assert [i["attrs"]["state"] for i in one["content"]] == ["TODO", "TODO"]
    assert all(i["attrs"]["localId"] for i in one["content"])


def test_adf_canonical_ignores_ids_and_state() -> None:
    a = adf.task_list(["x"])
    b = adf.task_list(["x"])
    b["content"][0]["attrs"]["state"] = "DONE"
    b["attrs"]["localId"] = "other"
    assert adf.canonical(a) == adf.canonical(b)
    assert adf.canonical(a) != adf.canonical(adf.task_list(["y"]))
