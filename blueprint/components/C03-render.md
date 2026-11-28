# C03: render — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-10 for the ROADMAP and Mermaid views; the SVG views come in a later work package).

## Purpose

Turn plain data into text views: the ROADMAP Markdown, Mermaid diagrams of the plan, the
architecture and the knowledge graph, and (later) themed inline SVG for the control tower. Every
function is pure and deterministic: data in, string out. Nothing here reads files or the network.

## Owns

- Paths: `melam/render/`, tests in `tests/render/`.
- Provides no contract. Uses K1 (C01 `Architecture`, `Work`), K2 (the plan as a plain dict, so C02 can import C03 without a cycle) and K7 (the graph dict, including the plan-layer `path` nodes for `owns` edges).

## Interface

Modules: `markdown.py`, `mermaid.py`, `svg.py` (later), `text.py` (escaping).

- `roadmap_markdown(plan: Mapping[str, Any], titles: Mapping[str, str], sizes: Mapping[str, str], states: Mapping[str, str] | None = None) -> str`: the whole `ROADMAP.md` (C02 decides when to write it).
- `waves_table(plan, sizes, states=None) -> str`: just the `## Waves` section (the golden test compares this).
- `architecture_markdown(arch: Architecture) -> str`: component table, data tables and flow steps, as in `system.md`.
- `plan_mermaid(plan, titles, needs: Mapping[str, list[str]]) -> str`: `flowchart LR`, one subgraph per wave, `needs` edges, critical-path nodes styled.
- `arch_mermaid(arch: Architecture, view: Literal["system", "platform"]) -> str`: `flowchart LR` from nodes and edges.
- `flow_mermaid(flow: Flow) -> str`: `sequenceDiagram` from a `[[devops.flow]]`.
- `graph_mermaid(graph: Mapping[str, Any], *, root: str | None = None, depth: int = 2, include_paths: bool = False, limit: int = 60) -> str`: a neighbourhood of the K7 graph.
- `mermaid_id(node_id: str) -> str`: `WP-07` becomes `WP_07`, `sys:c01-blueprint` becomes `sys_c01_blueprint`.
- `RenderError(Exception)`.
- Later, `svg.py`: `arch_svg(arch, view, uid) -> str`, `flow_svg(flow, uid) -> str`, `plan_svg(plan, uid) -> str`, `lifecycle_svg(uid) -> str`, plus `theme.css` text for the classes below.

CLI: none of its own. C10 calls it for `melam plan --write`, `melam sync` (control-tower source) and `melam graph`.

## Behaviour

1. Output is UTF-8, LF line endings, one trailing newline, no timestamps, no absolute paths. Lists are sorted by id unless the source order carries meaning (flow steps, `col`/`row`).
2. **Waves table:** `| Wave | Items | Est. hours |`. Each item is `WP-01 (S)` (gates as `G1 (gate)`), with `, <state>` appended when `states` is given. Hours come from `plan["eta"]["wave_hours"]`. Below it: critical path as `WP-01 -> WP-02 -> G1`, width, conflicts (`none` is the expected text), ready list, and the ETA total.
3. **Mermaid ids and labels:** ids pass through `mermaid_id`; labels are double-quoted and `"` becomes `#quot;`, `<` and `>` are escaped, and a label over 40 characters is wrapped with `<br/>`.
4. **Shapes by node kind:** actor `([x])`, component `[x]`, store `[(x)]`, guard `{{x}}`, external `[[x]]`, executor `[/x/]`. **Edges by kind:** data `-->`, control `-.->`, write `==>`; the label sits on the arrow. Nodes are declared in `(row, col, id)` order so Mermaid's layout is stable.
5. **Plan view:** `classDef critical` for nodes on the critical path, `classDef gate` for gates. Contract needs are drawn as dotted edges to a `K<n>` node only when asked (default off).
6. **Graph view:** breadth-first from `root` to `depth` over edges in both directions, capped at `limit` nodes (cut after sorting by distance then id; a `%% truncated` comment is added). `path` nodes (`file:<prefix>`) are skipped unless `include_paths`. `flows_to` edges keep their `label`.
7. **Safety:** every string is checked before drawing; one containing `://`, `@` or `.atlassian` raises `RenderError` rather than being drawn (fail closed on secrets and hostnames). `$JIRA_SITE_URL` as a literal is fine.
8. **SVG (later):** inline `<svg>` with no inline colours: every colour is a CSS class (`svg.diagram .edge`, `.edge.control`, `.edge.write`, `.node.<state>`) so light and dark themes work. Node `state` values become Melam states: `todo`, `running`, `review`, `blocked`, `merged`, `done`, `passed`, `external`. Arrowhead ids are prefixed with `uid`; all text is HTML-escaped; text is wrapped with a greedy word wrap.

## Errors and fail modes

- Pure functions raise `RenderError` (an unknown node kind, an edge to a missing node, a dangling lane id in a flow, an unsafe string). The CLI prints one line and exits 1; it never prints a traceback.
- An unknown `view` argument is a usage error: exit 2.
- Empty input renders an empty but valid diagram (`flowchart LR` and nothing else), not an error.

## Tests

- `tests/render/test_markdown.py::test_waves_table_row_per_wave_with_hours`
- `tests/render/test_markdown.py::test_roadmap_has_no_timestamp_and_ends_with_one_newline`
- `tests/render/test_markdown.py::test_states_appended_to_items`
- `tests/render/test_mermaid.py::test_ids_sanitised_and_labels_quoted`
- `tests/render/test_mermaid.py::test_edge_kind_arrows_and_node_shapes`
- `tests/render/test_mermaid.py::test_plan_view_marks_critical_path`
- `tests/render/test_mermaid.py::test_flow_view_is_sequence_diagram_in_step_order`
- `tests/render/test_mermaid.py::test_real_architecture_toml_renders_both_views`
- `tests/render/test_graph.py::test_neighbourhood_depth_limit_and_truncation_comment`
- `tests/render/test_graph.py::test_path_nodes_hidden_unless_requested`
- `tests/render/test_safety.py::test_url_or_email_in_label_raises`
- `tests/render/test_determinism.py::test_two_runs_are_byte_identical`

## Reuse

- Port the reference project's `scripts\tracking\diagrams.py` (194 lines, stdlib inline SVG, themed by CSS classes) to `melam/render/svg.py`: `Node`, `Edge`, `Step`, `wrap`, `graph`, `sequence`, `chain`. Keep the drawing code; change only the state vocabulary and the module docstring.
- Port the `svg.diagram` rules (lines 191 onward) from the reference project's `dashboard.css` into `theme.css`.
- The reference project's `dashboard.py` helpers `_nodes` and `_edges` (lines 1150-1167) show how to map `architecture.toml` entries to `Node` and `Edge`; adapt `architecture.*` to `system.*` and `platform.*` (K1).
- Mermaid code has no reference-project source; the shapes follow `blueprint/architecture/system.md`.

## Open questions

- Which work package builds the SVG views, and does the control tower embed SVG or Mermaid? Not in the architecture; this LLD defers SVG without naming a package.
