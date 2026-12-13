"""Where the app's own files are: beside this file, or beside the program when built as one."""
import os
import sys
from pathlib import Path

VERSION = "0.1.3"
PAGE = "https://github.com/B134x/crumbnote"
FROZEN = getattr(sys, "frozen", False)
HOME = Path(sys.executable if FROZEN else __file__).resolve().parent


def models_folder(program, local, built):
    """Where the models are. The built program keeps them outside its own folder, so a newer version
    finds them. A models folder linked beside the program was put there on purpose and is used as it is."""
    beside = program / "models"
    if not built or not local or beside.is_junction():
        return beside
    shared = Path(local) / "Crumbnote" / "models"
    if beside.is_dir() and not shared.exists():  # downloaded by an earlier version: moved, not fetched again
        try:
            shared.parent.mkdir(parents=True, exist_ok=True)
            beside.rename(shared)
        except OSError:  # another drive, or a file in use
            return beside
    if (beside / "checked").is_file() and not (shared / "checked").is_file():
        return beside
    return shared


MODELS = models_folder(HOME, os.environ.get("LOCALAPPDATA"), FROZEN)
