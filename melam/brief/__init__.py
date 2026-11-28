"""C08 brief: the resume brief of at most 30 lines, from the folded events and git (no network)."""

from .build import run, write_brief
from .facts import Facts, gather
from .render import render_brief

__all__ = ["Facts", "gather", "render_brief", "run", "write_brief"]
