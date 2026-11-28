# melam.brief (C08): the resume brief

`melam brief` prints a resume brief of at most 30 lines and refreshes `.melam/brief.md`: done since
the last brief, running lanes, what waits on Roshan, the next ready WPs and blockers. It reads the
folded events (K3), the plan's ready set (K2), `melam.toml` (K5) and git. It never touches the
network and writes nothing but `.melam/brief.md`.

The first line of the file is `<!-- generated <ISO time> -->`. The next run reads it to decide what
counts as "done since the last brief". Running the command twice in a row therefore empties the
"done" list on the second run; that is by design (the brief is a diff against the last one).

Exit codes: 0 whenever a brief was written (also with no events file or no git), 1 if
`.melam/brief.md` cannot be written, 2 if no `melam.toml` is found above the working directory.

## SessionStart hook (for Roshan to apply)

Nothing here edits a settings file. To have every session start with the brief, add this block to
`.claude/settings.json` (project) or `~/.claude/settings.json` (user). The hook's stdout is added
to the session context.

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "uv run --quiet melam brief"
          }
        ]
      }
    ]
  }
}
```

Notes:

- The command runs in the session's working directory, which must be inside the Melam project
  (it looks for `melam.toml` upward). Outside a project it exits 2 with one plain line and the
  session starts as usual.
- If `melam` is already on `PATH` (for example after `uv tool install`), `"command": "melam brief"`
  works too. `python -m melam brief` is the same command without the console script.
- Waiting on Roshan lists PRs in merge order. Until the lanes package (WP-14) exists, the order is a
  small local rule: dependency first, then lower risk, then smaller size, then id.
