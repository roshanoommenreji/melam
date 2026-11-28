# K1: blueprint files (`work.toml`, `architecture.toml`)

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

## `blueprint/work.toml`

```toml
[project]
key = "MELAM"          # Jira project key = Confluence space key; ^[A-Z][A-Z0-9]{1,9}$
name = "Melam"

[[gate]]
id = "G1"              # ^G\d+$
title = "Inception approved: ARCH-1.0 + scope freeze"
kind = "plan"          # plan | truth | arch | live | prod | checkpoint
needs = ["WP-07", "WP-08", "WP-09"]

[[wp]]
id = "WP-07"           # ^WP-\d{2,3}$
title = "First Jira/Confluence push"
stage = 1              # 1 | 2 | 3
needs = ["WP-05", "WP-06"]   # WP ids, gate ids, or contract ids (K1, K2, ...)
owns = [".melam/"]     # relative POSIX path prefixes this WP may change
size = "S"             # S | M | L
risk = "high"          # low | high
lane = "main"          # subagent | session | main | any
component = "C07"      # optional, ^C\d{2}$
contracts = ["K1", "K5"]   # optional: contracts its brief must quote
goal = "One paragraph for the lane brief"            # optional; else built from title + component
tests = ["tests/mirrors/test_push.py::test_dry_run"] # optional; else taken from the LLD's Tests
ac = ["Every WP has one Jira story whose links match its needs"]   # one or more
```

**Invariants.** `melam check` enforces all of these, and the scratch check does too until then.

1. Ids are unique across `wp` and `gate` and match the patterns above.
2. Every `needs` entry is a WP id, a gate id, or a contract id with a file at
   `blueprint/contracts/K<n>-*.md`.
3. The `needs` graph has no cycle.
4. Each `owns` entry is relative and POSIX, with no `..` and no leading `/`. An entry ending in `/` is
   a directory; otherwise it is one file. Two entries overlap when they are equal, or when one is a
   directory and the other lies inside it, compared without case (Windows). `melam/cli.py` and
   `melam/cli.pyx` do not overlap.
5. No `owns` entry overlaps a frozen path:
   - any file in the effective `BASELINE.lock` (K8);
   - `blueprint/BASELINE.lock` itself;
   - `blueprint/architecture/`;
   - `blueprint/contracts/`;
   - `melam/guard/`.

   The only exception is a WP that a gate of kind `plan` (Inception) needs, directly or through
   other WPs. Those WPs wrote the frozen files before the first lock existed, so they stay valid
   after it. Every other WP must not own a frozen path.
6. Two WPs in the same computed wave (K2) have no overlapping `owns`.
7. A gate has no `owns`, `size`, `risk` or `ac`. Its stage is the highest stage among the WPs it
   needs (used to place it in a Jira epic and a ROADMAP section).
8. Every WP has at least one `ac`.
9. **Status is never stored here.** It comes from events (K3).

## `blueprint/architecture/architecture.toml`

This generalises the reference project's schema: `architecture.*` becomes `system.*`, and `azure.*` / `infra.*`
become `platform.*`.

| Table | Required keys | Optional keys |
|---|---|---|
| `[meta]` | `project`, `baseline` | |
| `[[system.node]]`, `[[platform.node]]` | `id`, `label`, `kind`, `definition` | `sub`, `col`, `row`, `access`, `owns`, `provides`, `uses`, `inputs`, `outputs` |
| `[[system.edge]]`, `[[platform.edge]]` | `from`, `to`, `label`, `kind` | |
| `[[devops.flow]]` | `id`, `title`, `trigger`, `outcome`, `lanes` (list of `[id, label]`), `steps` | |
| step (inline table) | `from`, `to`, `kind`, `label` | `note` |
| `[[devops.environment]]` | `id`, `name`, `where`, `runs`, `gets` | |

The allowed values are:

| Field | Values |
|---|---|
| Node `kind` | `actor`, `component`, `store`, `guard`, `external`, `executor` |
| Edge `kind` | `data`, `control`, `write` |
| Step `kind` | `call`, `return`, `write`, `self` |

**Invariants:**
1. Node ids are unique within a view, and edges reference nodes in the same view.
2. A step's `from` and `to` are lane ids of its flow.
3. A node of kind `component` or `guard` that is one of Melam's components has `sub = "C<nn>"` and
   a non-empty `owns`.
4. Contract ids in `provides` and `uses` exist as files.
5. No real hostname, ID or token appears anywhere. Write `$JIRA_SITE_URL`.
