"""Launch from any current directory: python path/to/start.py."""
import os
from pathlib import Path
import sys

os.chdir(Path(__file__).resolve().parent)
from oncall.__main__ import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.extend(["serve", "--open"])
    sys.exit(main())
