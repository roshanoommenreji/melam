# ACR-003: neutral names for the private reference project (before the repo goes public)

| Field | Value |
|---|---|
| Kind | minor (additive) |
| Version | ARCH-1.2 → ARCH-1.3 |
| Affects | `blueprint/architecture/architecture.toml`, `blueprint/architecture/platform.md`, `blueprint/contracts/K1-blueprint-files.md`, `scripts/dev/install-hooks.sh`: wording only |
| Impact | None. No contract, field, rule or behaviour changes. No lane is running |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

Roshan decided to make the `melam` repository public, and confirmed that the second reference
project, which Melam's schema and tooling were generalised from, is private work. Four frozen
files name it. A name in a public frozen file cannot be removed later without another ACR, so the
cheapest time to remove it is now, before the first public release.

## Change

Wording only, in the four frozen files above: the private project's name becomes "the reference
project". The same replacement is made in the free files (`CLAUDE.md`, design docs, `work.toml`,
`docs/method.md`, `.gitleaks.toml`, `pyproject.toml`, test fixtures), and local folder paths to
that project are removed. `ROADMAP.md` is regenerated from `work.toml`. The method's worked ACR
example uses a made-up `order_event` contract instead of the private project's real one.

No schema, field, rule or contract text other than that name changes. `BASELINE.lock` is re-locked
as ARCH-1.3 (21 files, unchanged list).

## Alternatives considered

- **Publish with the name in place.** Rejected: it names a private project, its tooling and its
  folder in a public, permanent history.
- **Rewrite git history instead.** Not done by this ACR, and **its limit is real**: this change
  cleans the files at HEAD only. Going public shows the whole history, and 5 of its 20 commits
  touch the name (3 name the project's folder, 3 hold the local user path). Rewriting history
  would remove that, but it breaks the approval record the method relies on (the merge commits
  and tags `arch-v1.0` to `arch-v1.2`) and needs a force-push to `main`, which the guard blocks.
  The decision on history (publish it as it is, or publish a fresh single-commit snapshot instead)
  belongs to Roshan and is separate from this ACR.
- **Leave the four frozen files and scrub only the free ones.** Rejected: the name would remain in
  the baseline itself.

## Impact

None on behaviour. Tests and checks are unchanged apart from one renamed test name in the Stage 3
adopt design (`test_reference_style_arch_converts_to_k1_schema`).

## Migration

None.

## Rollback

Revert the merge through a new ACR (ARCH-1.4) restoring the earlier wording. The lock version only
goes up.
