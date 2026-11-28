"""`.env` loading. Called by a command when it runs, never at import time."""

from __future__ import annotations

from pathlib import Path

from .errors import MirrorConfigError

REQUIRED = ("JIRA_SITE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")


def load_env(path: Path = Path(".env")) -> dict[str, str]:
    """Read KEY=VALUE lines. A leading BOM is stripped; comments and blank lines are ignored.

    Raises MirrorConfigError (exit code 2) naming the missing keys. Values are never printed."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise MirrorConfigError(
            f"No {path.name} file at {path}. Create it with {', '.join(REQUIRED)}."
        ) from None
    except (OSError, UnicodeDecodeError):
        raise MirrorConfigError(
            f"Could not read {path}. Check that it is a UTF-8 text file."
        ) from None
    env: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        env[key] = value
    missing = [k for k in REQUIRED if not env.get(k)]
    if missing:
        raise MirrorConfigError(f"{path.name} is missing {', '.join(missing)}.")
    if not env["JIRA_SITE_URL"].lower().startswith("https://"):
        raise MirrorConfigError(f"JIRA_SITE_URL in {path.name} must start with https://.")
    return env
