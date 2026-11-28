# C10: surface — low-level design

> LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (CLI wiring, across the WPs of the other components) and Stage 3 (plugin packaging, only if picked at G2).

## Purpose

C10 is the front door: one `melam` command that routes to the other components, with the same exit codes and plain error lines everywhere. In Stage 3 it also packages Melam as a Claude Code plugin (skills, slash commands, hooks). It holds no logic of its own beyond routing and output.

## Owns and contracts

- Owns `melam/cli.py` and `plugin/` (architecture.toml). Tests in `tests/cli/`, granted by the WP's `owns`.
- Provides K6 (the CLI). Uses every component's `run` function; it depends on no other contract.
- It does not own `melam/__main__.py`, `melam/__init__.py` or the `[project.scripts]` entry in `pyproject.toml`; see Open questions.

## Interface

- `melam/cli.py`: `main(argv: list[str] | None = None) -> int`: parse, dispatch, return the exit code.
- `melam/cli.py`: `build_parser() -> argparse.ArgumentParser`: one sub-parser per K6 command.
- `melam/cli.py`: `find_root(start: Path) -> Path`: the nearest folder upward holding `melam.toml` (or `blueprint/`).
- `melam/cli.py`: `class MelamError(Exception)` with `code: int` and `message: str`. Components raise it for expected failures.
- Each component exposes `run(args: argparse.Namespace) -> int`, imported only when its command is used.
- `melam/__main__.py` is one line, `raise SystemExit(main())`, so `python -m melam` works.

Command routing (K6, exactly):

| Command | Handled by |
|---|---|
| `check` | C01 `melam.blueprint.check.run` |
| `plan [--json] [--lanes N] [--write]` | C02 `melam.plan.cli.run` |
| `event <id> <event> [--by B] [--ref R] [--note N]`, `status [--json]` | C04 `melam.events.cli.run` |
| `brief` | C08 `melam.brief.build.run` |
| `brief --wp ID` | C05 `melam.lanes.cli.run_brief` |
| `arch status`, `arch lock`, `arch verify [--base REF]`, `acr new <slug>` | C06 `melam.guard.cli.run` |
| `sync [--apply]` | C07 `melam.mirrors.sync.run` |
| `graph build\|impact\|ready\|conflicts\|coverage\|why\|drift` | C11 `melam.graph.cli.run` |
| `retro [--json]` | C09 `melam.retro.cli.run` |

`melam adopt` is not in K6. Until an ACR adds it, C12 is reached as `python -m melam.adopt` (see C12).

## Behaviour

**Dispatch (Stage 2).**
1. Make stdout and stderr UTF-8 (`reconfigure(encoding="utf-8")`), so the em dashes in output survive a Windows console.
2. Parse `argv`. `--help` works for `melam` and for each command. An unknown command or bad argument exits 2 with one line: `melam: unknown command 'x'; try melam --help`.
3. Find the root with `find_root(cwd)`. `melam arch`, `melam check` and `melam graph build` work without a built graph; everything else needs `melam.toml`.
4. Import the handler module for the command only. Importing `melam.cli` reads no `.env`, no git and no network (K5 rule 4).
5. Call the handler. Return its integer. A handler may return only 0, 1 or 2.

**Exit codes (K6).** 0 is OK, allowed, or no change needed. 1 is a failed check or a refused action. 2 is a usage or environment error: a missing `.env` key, no network, a bad argument.

**Errors.**
- A `MelamError` prints `melam: <message>` to stderr, one line, and returns its code. The message says what went wrong and what to do.
- Any other exception prints `melam: internal error (<ExceptionName>); set MELAM_DEBUG=1 for details`, returns 2 and writes no traceback. With `MELAM_DEBUG=1` the traceback is printed.
- `BrokenPipeError` (output piped into `head`) exits 0 quietly.
- A line never contains a token, an email or the site address. The `redact()` helper replaces `JIRA_API_TOKEN`, `JIRA_EMAIL` and `JIRA_SITE_URL` values in every message before printing, as a last guard.

**Stage stubs.** A command whose component is not built yet prints `melam: 'graph impact' is not built yet (Stage 3)` and exits 2. Stage 1 module entry points stay valid after Stage 2: `python -m melam.guard ...` and `python -m melam.mirrors.push` call the same `run` functions.

**Plugin (Stage 3, only if picked at G2).** Source lives in `plugin/` in this repo. A packaging script copies it, plus the `melam/` package, to the skill market folder:

```
Desktop\Claude\skill market\plugins\melam\
  .claude-plugin\plugin.json   name, version (semver 0.y.z), description, author
  skills\melam\SKILL.md        when to use Melam; the gates; "ask the graph before re-reading files"
  commands\                    plan.md, brief.md, sync.md, status.md, acr.md (each calls `melam ...`)
  hooks\hooks.json             PreToolUse guard and SessionStart brief
  lib\melam\                   the Python package (stdlib only)
  bin\run.py                   adds lib\ to sys.path, calls melam.cli.main
```

`hooks.json` runs commands such as `python "${CLAUDE_PLUGIN_ROOT}/bin/run.py" guard hook` for PreToolUse (matcher `Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell`) and `... brief` for SessionStart. Paths are quoted because Windows folders may hold spaces. One entry is added to the skill market's `.claude-plugin/marketplace.json`, and that change reaches `main` by Roshan's merge like any other. Only tagged releases are published.

## Errors and fail modes

- Exit 0, 1 or 2 as above; nothing else is returned.
- A hook that errors must fail closed (K8): `bin/run.py guard hook` treats an import or Python failure as "deny edits under frozen paths".
- If `python` is missing on the PATH, the plugin hook cannot run. The plugin's SKILL.md tells the user to install Python 3.11.

## Tests

- `tests/cli/test_cli.py::test_every_k6_command_is_routed`
- `tests/cli/test_cli.py::test_unknown_command_exits_2_with_one_line`
- `tests/cli/test_cli.py::test_melam_error_prints_one_line_and_its_code`
- `tests/cli/test_cli.py::test_unexpected_exception_has_no_traceback_unless_debug`
- `tests/cli/test_cli.py::test_import_cli_reads_no_env`
- `tests/cli/test_cli.py::test_broken_pipe_exits_0`
- `tests/cli/test_cli.py::test_redact_hides_token_email_and_site`
- `tests/cli/test_cli.py::test_python_dash_m_melam_matches_console_script`
- `tests/cli/test_plugin.py::test_hooks_json_uses_plugin_root_and_quotes_paths`
- `tests/cli/test_plugin.py::test_plugin_json_has_semver_and_no_hostnames`

## Reuse

- The `guard(main)` wrapper in `Desktop\Claude\AWS AI\scripts\tracking\atlassian_http.py` is the model for "one plain line, no traceback"; here it is generalised to `MelamError`.
- An existing plugin under `Desktop\Claude\skill market\plugins\` (to be checked when Stage 3 starts) is the template for the manifest layout.

## Open questions

- K6 shows `uv run melam` and `python -m melam`, but `melam/__main__.py`, `melam/__init__.py` and `pyproject.toml` are owned by no component. Which WP owns them?
- `plugin/hooks/hooks.json` wires the guard but is not in the frozen list (K8). A lane could edit it and switch the guard off in the plugin. Add it to the lock by ACR before Stage 3.
- `melam adopt` is named in the method but missing from K6; adding it needs an ACR.
- Which stage-3 WP owns the packaging script, since `scripts/` is outside C10's prefixes?
