"""`python -m melam.lanes select|brief|report|card|order|inbox ...` (works before `melam` does)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
