"""`python -m melam.mirrors` is the same as `python -m melam.mirrors.sync`."""

from __future__ import annotations

import sys

from .sync import main

sys.exit(main())
