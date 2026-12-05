# ACR-005: `melam retro` can be told which generated-looking files are hand-maintained

| Field | Value |
|---|---|
| Kind | minor (additive) |
| Version | ARCH-1.4 → ARCH-1.5 |
| Affects | `blueprint/contracts/K5-melam-toml.md` (new optional `[retro]` table), `melam/blueprint/settings.py` and `model.py` (parse it), `melam/retro/metrics.py` (use it), `blueprint/BASELINE.lock` |
| Impact | Other lanes: none. Melam's own `melam.toml` is unchanged, so its retro output is unchanged. An Adopt project that keeps its own `ROADMAP.md` by hand sets `[retro] generated_files = ["ROADMAP.md"]` |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

The Thalam pilot (docs/pilot/phase-1.md, finding 7) maintains `ROADMAP.md` by hand. `melam retro`
metric 4 always treats `ROADMAP.md` as a generated file and reports its content as a hand edit.
Whether a file is generated is a fact about the project, not about Melam. K5 lists its tables and
keys exhaustively and rejects unknown ones (rule 1), so the setting needs an ACR.

## Change

1. **K5** gains an optional table `[retro]` with one key, `generated_files`: an array of
   repo-relative POSIX paths, validated like `[guard].files`. Absent or `[]` means no opt-out.
2. **`melam/blueprint/settings.py`** accepts it and exposes `Settings.retro_generated_files`
   (default `()`). The path checks are shared with `[guard].files`.
3. **`melam/retro/metrics.py`**: `hand_edits_to_generated` drops the listed files (compared
   case-insensitively) from its candidates. A missing or broken `melam.toml` means no opt-out;
   `melam check` reports the breakage.
4. Re-lock as ARCH-1.5.

## Alternatives considered

- **Detect a hand-maintained ROADMAP.md (no generated header, no `work.toml`).** Heuristics
  guess wrong silently. Rejected.
- **A marker inside each file.** It would edit the file and only works for Markdown. Rejected.
- **A flag on `melam retro`.** Not remembered between runs and not reviewable. Rejected.

## Impact

Metric 4 for a listed file is neither counted nor noted. All other files are checked as before.
The opt-out can hide a real hand edit of a truly generated file, but only through a reviewed
change to `melam.toml`.

## Migration

None for Melam. The pilot adds `[retro]` and `generated_files = ["ROADMAP.md"]`.

## Rollback

Revert through a new ACR (ARCH-1.6) that removes `[retro]` from K5 and the parser. Projects that
set it then remove the table in the same step.
