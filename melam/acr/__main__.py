"""`python -m melam.acr new <slug>` works before the dispatcher exists."""

from __future__ import annotations

import sys

from .cli import main

sys.exit(main())
