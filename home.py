"""Where the app's own files are: beside this file, or beside the program when built as one."""
import sys
from pathlib import Path

VERSION = "0.1.0"
PAGE = None  # the public project page, once there is one
FROZEN = getattr(sys, "frozen", False)
HOME = Path(sys.executable if FROZEN else __file__).resolve().parent
