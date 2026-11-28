# Melam (മേളം)

Architecture-first, parallel build system for Claude Code. You approve one architecture; Melam
computes the plan (waves, critical path, conflicts) from it, gives each independent work package
its own lane, keeps the approved architecture frozen (changes only through a separately approved
ACR), and generates the roadmap, Jira, Confluence and a control tower instead of hand-updating
them. Built because about two thirds of Kaval's PRs and commits were paperwork, release records
and plumbing rather than features.

- How it works: `docs/method.md` · Architecture: `blueprint/architecture/` · Plan: `ROADMAP.md`
- Why: `docs/retro/2026-11-23-kaval-retrospective.md`

Status: Stage 2 (Core), built with its own method. Python 3.11, standard library only;
`uv sync && uv run pytest -q`. Licence: MIT.
