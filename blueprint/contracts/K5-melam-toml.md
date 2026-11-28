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
```

## Rules

1. Unknown tables or keys are errors (`melam check` exits 1).
2. **`merge.auto` does not exist.** Any key under `[merge]` other than `mode` is an error.
   Nothing merges automatically.
3. No value may contain `://`, `@` or `.atlassian`. Addresses belong in `.env`.
4. `.env` keys that Melam reads are `JIRA_SITE_URL`, `JIRA_EMAIL` and `JIRA_API_TOKEN`. They are
   read only when a sync runs. Nothing is read when the module is imported.
