"""Entry point for `python -m gmail_cleaner`."""

import sys
import os

# Ensure UTF-8 output on Windows consoles
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from gmail_cleaner.cli import main

if __name__ == "__main__":
    main()

