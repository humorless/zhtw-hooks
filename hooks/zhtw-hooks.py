#!/usr/bin/env python3
"""Entry point: put the repo root on sys.path and run the CLI."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zhtw_hooks.cli import main

if __name__ == "__main__":
    sys.exit(main())
