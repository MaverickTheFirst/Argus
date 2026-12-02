"""Entry point for running Argus via `python3 -m argus`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
