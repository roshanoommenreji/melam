"""`python -m melam.events event|status ...` (works before the dispatcher lands)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
