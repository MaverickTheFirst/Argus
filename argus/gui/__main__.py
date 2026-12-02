"""Entry point for running the Argus GUI via `python3 -m argus.gui`."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
