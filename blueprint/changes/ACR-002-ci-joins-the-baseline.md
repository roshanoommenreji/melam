# ACR-002: The CI workflow joins the baseline

| Field | Value |
|---|---|
| Kind | minor (additive) |
| Version | ARCH-1.1 → ARCH-1.2 |
| Affects | `melam/guard/rules.py`, `blueprint/contracts/K8-acr-lock-guard.md` (rules 2 and 3), `blueprint/BASELINE.lock`, and the new `.github/workflows/ci.yml` (frozen from this ACR on) |
| Impact | WP-11 (this ACR). No other lane reads these paths. After the merge, any change to the CI workflow needs its own ACR, so WP-10, WP-12 and WP-13 cannot touch `.github/workflows/ci.yml` |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

`arch-verify` is the only check that sees a baseline change a lane's hook missed (K8). It only
protects `main` if it runs, and it runs from a workflow file. Today there is no workflow, and once
there is one, any PR could edit it: delete the `arch-verify` job, make it exit 0, or point it at
the wrong base. The baseline would then be frozen only by the local hook, which a lane that edits
through `python -c` or `git apply` can step around (C06, "Errors and fail modes").

So the workflow that runs the guard has to be under the guard. C06 listed this as an open question
("the workflow and ruleset files are not in the lock, so a lane could weaken `arch-verify`"), and
K8 rule 4 reserves the move for an ACR in WP-11.

## Change

1. Add `.github/workflows/ci.yml`: lint, types, tests, gitleaks over the full history, and the
   `arch-verify` job, on every pull request to `main` and every push to `main`. Actions are pinned
   to full commit SHAs, permissions are `contents: read`, and there are no secrets.
2. In `melam/guard/rules.py`, add `.github/workflows/ci.yml` to `FROZEN_FILES` and to
   `FAIL_CLOSED_FILES`. `lock` rebuilds the file set from those patterns, so the lock lists it
   (21 files, up from 20).
3. K8 rule 2 names the workflow among the frozen files, and rule 3 names it in the fail-closed
   list.
4. Re-lock as ARCH-1.2.
5. Outside the baseline (free tier, same PR): `melam acr new` in `melam/acr/` and the prepared
   ruleset `.github/rulesets/main.json`. The ruleset is not applied by this PR.

Tests: `tests/guard/test_hook.py::test_ci_workflow_is_frozen_off_acr` shows an edit to the
workflow is denied off an ACR branch and allowed on one with its doc;
`::test_ci_workflow_is_listed_by_lock_and_fail_closed` checks that `lock` lists it and that the
hook fails closed on it.

## Alternatives considered

- **Freeze the whole `.github/` directory.** Stronger, but `.github/rulesets/main.json` and future
  templates would then need an ACR each time for no safety gain; only the workflow that runs the
  guard decides whether the guard runs. Rejected.
- **Leave the workflow free and rely on the GitHub ruleset to require `arch-verify`.** A PR can
  edit the workflow in the same PR that it is checked by, so the check that runs is the PR's own,
  weakened version. Rejected.
- **A separate `arch-verify.yml` file (the C06 wording).** Splits one pipeline in two with two
  checkouts, and the required test checks would then live in an unfrozen file. One frozen `ci.yml`
  is simpler. C06's text is guidance and is updated later.
- **A CODEOWNERS rule on the workflow.** Needs a second reviewer; there is one maintainer. Rejected.

## Impact

- The guard's rules gain one frozen path. The 69 existing guard tests still pass; two are added.
- From the merge on, a PR that changes `.github/workflows/ci.yml` must be an `acr/ACR-nnn-*`
  branch with its doc and a bumped lock, or `arch-verify` fails it.
- The ruleset is applied after this merges, on Roshan's go, because the `arch-verify` check must
  have run once before GitHub lets it be required.

## Migration

None for code. After the merge: `git pull`, then `python -m melam.guard status` should report
ARCH-1.2 and 21 files. Roshan then applies the ruleset with the `gh api` command in the PR body.

## Rollback

Revert the merge through a new ACR (ARCH-1.3) that removes the workflow from the frozen lists and
the lock. The lock version only goes up.
