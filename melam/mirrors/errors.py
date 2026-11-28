"""Errors the mirror commands expect. Each one prints as a single plain line (contract K6)."""

from __future__ import annotations


class MirrorError(Exception):
    """An expected failure: the message is the one line shown, `exit_code` is the CLI's code."""

    exit_code = 1

    def __init__(self, message: str, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class MirrorConfigError(MirrorError):
    """A usage or environment problem: a missing `.env` key, a bad setting, no network."""

    exit_code = 2
