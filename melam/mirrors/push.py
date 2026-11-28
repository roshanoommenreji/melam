"""`python -m melam.mirrors.push` is kept as a thin alias for `python -m melam.mirrors.sync`.

Stage 1's mirror command grew into `melam sync` (WP-12), which also mirrors ROADMAP.md and the
approved baseline. Same flags, same exit codes, so nothing that called `push` needs to change.
"""

from __future__ import annotations

import sys

from .sync import load_env, main, run

__all__ = ["load_env", "main", "run"]

if __name__ == "__main__":
    sys.exit(main())
