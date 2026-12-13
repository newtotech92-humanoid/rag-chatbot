"""Allow ``python -m src "question"`` as a thin alias to ``src.ask``."""

from __future__ import annotations

import sys

from src.ask import main

if __name__ == "__main__":
    sys.exit(main())
