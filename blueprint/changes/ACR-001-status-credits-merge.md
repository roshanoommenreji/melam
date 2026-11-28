# ACR-001: `guard status` credits the merge commit; banners stop naming a version

| Field | Value |
|---|---|
| Kind | minor (additive) |
| Version | ARCH-1.0 → ARCH-1.1 |
| Affects | `melam/guard/gitio.py`, `melam/guard/__main__.py`, the banner line of the 4 architecture files and 8 contracts, K8 rule 4, K1 rule 5 (wording) |
| Impact | WP-10 builds K1 rule 5 from the clarified text; WP-11 re-locks on top of ARCH-1.1. No lane is running, so none pauses |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

The first live run of `python -m melam.guard status` after G1 printed:

```text
Approved by the merge ca6765a (…): feat(WP-09): baseline and merge guard v0, ARCH-1.0 lock proposed
```

`ca6765a` is the last commit inside PR #1. The approval was Roshan's merge, `ae52ac4`. K8 rule 5
already says the approval record is "the merge commit or PR that last changed the lock on main", so
the code breaks its own contract. The cause is that `git log -1 <ref> -- <path>` walks into the
merged branch and finds the inner commit first.

Separately, the 12 frozen files open with "Baseline ARCH-1.0, proposed 2026-11-23. Frozen once …
merges". That went stale at G1 and would go stale again on every version bump: this ACR alone would
make all 12 say the wrong version. That is hand-kept status, which the method says to derive instead.

## Change

1. `gitio.last_commit_touching` adds `--first-parent`, so it stays on `main`'s own history and
   returns the merge commit.
2. `cmd_status` reads the PR number from a GitHub merge subject (`Merge pull request #N from …`) as
   well as a squash subject (`… (#N)`).
3. Each frozen file's banner becomes version-free: frozen because `blueprint/BASELINE.lock` lists
   it, with the version and approval record from `python -m melam.guard status`.
4. K8 rule 4 says the CI workflow joins the lock "through an ACR in WP-11" instead of "as ACR-001",
   since this ACR took that number. WP-11's AC in `work.toml` and the C06 LLD now say ACR-002.
5. K1 rule 5 states its exception exactly: a WP that a `plan` gate needs, directly or through other
   WPs, may own a frozen path, because it wrote those files before the first lock. The old text
   ("in practice: before any lock exists on main") made `scratch_check.py --check` fail on `main`
   since G1, flagging WP-01, WP-02 and WP-09. The script now applies the exception as written. Any
   other WP that owns a frozen path is still refused.
6. Re-lock as ARCH-1.1.

Tests: a new test in `tests/guard/test_cli.py` builds a branch that changes the lock, merges it
with `--no-ff` under a GitHub-style subject, and checks that `status` names the merge and its PR.

## Alternatives considered

- **Ask GitHub (`gh pr list --search <sha>`)** for the PR that changed the lock. This is more exact
  for squash merges, but needs network and auth inside a command that must work offline and in CI.
  Rejected for now; `--first-parent` is correct for every merge style GitHub offers.
- **Fix the code only and leave the banners.** This ACR would then leave 12 frozen files naming the
  wrong version, and every later ACR would have to edit all 12. Rejected.
- **Keep the version in the banners and update them on every bump.** That is churn with no
  information the lock does not already hold. Rejected.

## Impact

- `guard status` output changes on its last line only. Nothing parses it.
- Hook, pre-commit and verify behaviour do not change. The existing 67 guard tests still pass.
- WP-11 (CI `arch-verify`) starts from ARCH-1.1 and bumps to ARCH-1.2 when its workflow joins the lock.

## Migration

None. After the merge, run `git pull` and `python -m melam.guard status`. It should print
`Approved by the merge <this PR's merge sha> (…, PR #<n>)`.

## Rollback

Revert the merge commit through a new ACR (ARCH-1.2) that restores the ARCH-1.0 file contents. The
lock version only goes up.
