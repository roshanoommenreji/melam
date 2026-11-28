# Melam: platform architecture

> **Frozen.** `blueprint/BASELINE.lock` lists this file, so it changes only through an ACR. The
> baseline version and its approval come from `python -m melam.guard status`. Machine-readable
> twin: `architecture.toml`, view `platform`.

## Where Melam runs

| Layer | What | Version checked 2026-11-23 |
|---|---|---|
| Machine | Roshan's Windows 11 laptop | Windows 11 Home |
| Agent runtime | Claude Code CLI + VS Code extension | 2.1.327 |
| Language | Python, standard library only at runtime | 3.11.9 |
| Dev tooling | uv, pytest, ruff, mypy (strict) | uv 0.11.7, pytest 9.2.0, ruff 0.17.6, mypy 2.4.1 |
| Source control | git, GitHub CLI | git 2.49.0, gh 2.90.0 (logged in; `repo` and `workflow` scopes) |
| Secret scanning | gitleaks | 8.30.1 |
| Vault tooling | Node (vault's Project Radar scanner) | 24.15.0 |

There are no servers, cloud accounts or containers of its own. Infra cost is **$0**. The only
running cost is Claude plan usage, which parallel lanes consume faster, so `lanes.max` defaults
to 4.

## External platforms

| Platform | Used for | Access | Interface |
|---|---|---|---|
| GitHub | Repo, PRs, Actions CI, branch ruleset | `gh` (keyring login) | git, REST through `gh` |
| Atlassian Cloud, Jira | Mirror: an epic per stage, a story per WP labelled with its wave, `needs` links | API token in `.env` | REST v3, Agile 1.0 |
| Atlassian Cloud, Confluence | Mirror: method, retro, architecture baseline, contracts, LLD | Same token | REST v2 |
| claude.ai Artifacts | Control tower (private) | The Claude account | Artifact tool |
| Obsidian vault (`Desktop\Claude\vault`) | Project pointer note, daily log, decisions | Local files | Markdown |

The Atlassian site is the one shared with Kaval and the reference project (the "planning site"). Its address
lives only in `.env` as `JIRA_SITE_URL` and is never committed.

## Executors (who runs the lanes)

| Executor | Runs on | Status | Notes |
|---|---|---|---|
| Native Claude Code: `claude --bg -n <wp>`, subagents with `isolation: worktree`, Agent View, `SendMessage` | The laptop | **Default** | Has every local skill, hook and plugin. Lanes stop when the laptop sleeps. |
| Claude Code Projects (cloud coordinator + threads) | Anthropic cloud | Optional, once access is confirmed | Not in VS Code or the CLI; use claude.ai/code, the desktop app or the phone. **Cloud threads ignore `.claude/settings.json` hooks**, so the CI check carries the freeze. No laptop tools or secrets unless added on purpose. |
| Scion (Google, alpha) | A Linux or macOS host only | Possible spike later | It cannot run agents on Windows. A host would be the AWS devbox or the Kali laptop. |

## Identity and secrets

- **`.env`** (gitignored and checked with `git check-ignore`) holds `JIRA_SITE_URL`, `JIRA_EMAIL`
  and `JIRA_API_TOKEN`, copied from Kaval's `.env` without being printed. The token is Roshan's
  own and is read only when a sync runs (`load_env()` is lazy).
- **GitHub:** the `gh` keyring login. Claude may push `wp/*` and `acr/*` branches and open PRs. It
  may not merge and may not push to `main`; the merge guard enforces this.
- **Nothing else** goes to a cloud executor unless an ACR adds it.

## Network

Outbound HTTPS only, to GitHub, Atlassian and Anthropic. Nothing listens. Kaval's HTTP client
rules carry over: a 30-second limit per wait, GETs retried, writes never repeated, redirects never
followed (so the login is never sent to another host).

## Limits and costs

| Item | Limit |
|---|---|
| Parallel lanes | `lanes.max = 4` by default (`melam.toml`) |
| GitHub Actions | Free minutes; CI is lint, types, tests, gitleaks and `arch-verify` |
| Atlassian | Free plan on the planning site; a sync is idempotent and rate-light |
| Claude usage | Lanes default to Sonnet; Opus for architecture and review |
