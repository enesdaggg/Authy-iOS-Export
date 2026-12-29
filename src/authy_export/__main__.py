"""Allow the tool to run as ``python -m authy_export``."""

import sys

from authy_export.cli import main

if __name__ == "__main__":
    sys.exit(main())
