# K5: `melam.toml` (project settings)

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

The file sits at the repo root and is committed. **It holds keys only.** Hostnames, emails and
tokens live in `.env`.

```toml
[project]
name = "Melam"
key = "MELAM"            # Jira project key and Confluence space key
mode = "start"           # start | adopt

[ceremony]
tier = "lean"            # lean | course

[lanes]
max = 4                  # 1-8
default_model = "sonnet" # haiku | sonnet | opus | fable
executor = "native"      # native | projects | scion

[merge]
mode = "stream"          # stream | batch. Roshan merges either way.

[mirrors]
jira_project = "MELAM"
confluence_space = "MELAM"
artifact_url_file = ".melam/control-tower.url"   # gitignored file holding the artifact link

# Optional. Without it the default list below applies.
[guard]
files = [                # the enforcement files this project freezes (K8 rule 2)
  ".github/workflows/ci.yml",   # the CI workflow that runs `arch-verify`
  ".claude/settings.json",      # the hook wiring
  "scripts/dev/install-hooks.sh",   # the hooks installer
]

# Optional. Files this project keeps by hand although `melam retro` would see them as generated.
[retro]
generated_files = ["ROADMAP.md"]
```

## Rules

1. Unknown tables or keys are errors (`melam check` exits 1).
2. **`merge.auto` does not exist.** Any key under `[merge]` other than `mode` is an error.
   Nothing merges automatically.
3. No value may contain `://`, `@` or `.atlassian`. Addresses belong in `.env`.
4. **`[guard]` is optional and has one key, `files`** (added by ACR-004): an array of
   repo-relative POSIX paths, the project's enforcement files.
   - Absent `[guard]`, or absent `files`: the default list, `scripts/dev/install-hooks.sh`,
     `.claude/settings.json`, `plugin/hooks/hooks.json` and `.github/workflows/ci.yml`.
   - `files = []`: this project freezes no enforcement files.
   - Each entry is a non-empty string, relative, with `/` separators only, no `..`, none of
     `*`, `?` or `[`, and no `://` or `@`. Anything else is an error.
   - A listed file that does not exist yet is skipped. `lock` lists a file only when it exists.
5. **`[retro]` is optional and has one key, `generated_files`** (added by ACR-005): an array of
   repo-relative POSIX paths that `melam retro` does not count as hand edits of a generated file
   (metric 4). Absent, or `[]`: no opt-out, so ROADMAP.md and every file with a generated header
   are checked as before. Entries follow the same rules as `[guard].files`. Paths match
   case-insensitively.
6. `.env` keys that Melam reads are `JIRA_SITE_URL`, `JIRA_EMAIL` and `JIRA_API_TOKEN`. They are
   read only when a sync runs. Nothing is read when the module is imported.
