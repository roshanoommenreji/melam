#!/usr/bin/env bash
# Re-run every retro measurement. All commands are read-only.
# Usage: KAVAL_REPO=<path to Kaval repo> TRANSCRIPT_DIRS=<dir1:dir2> bash run-all.sh
# (TRANSCRIPT_DIRS is separated by ":" on Linux/macOS/Git Bash, ";" on native Windows Python.)
set -euo pipefail
: "${KAVAL_REPO:?set KAVAL_REPO to the Kaval repo path}"
here="$(cd "$(dirname "$0")" && pwd)"
for s in git_timeline commit_mix pr_anatomy volume plan_and_dod scope journal_signals \
         ci_and_merge; do
  echo "=== $s"
  python "$here/$s.py" "$KAVAL_REPO"
done
if [ -n "${TRANSCRIPT_DIRS:-}" ]; then
  echo "=== sessions"
  IFS=':' read -r -a dirs <<< "$TRANSCRIPT_DIRS"
  python "$here/sessions.py" "${dirs[@]}"
fi
