"""Where the built program starts. From source, app.py is run directly."""
import os
import sys

import home

for name in ("stdout", "stderr"):  # a program with no console has neither, and the downloader writes to both
    if getattr(sys, name) is None:
        setattr(sys, name, open(os.devnull, "w"))

if home.FROZEN:
    os.environ["PATH"] = str(home.HOME / "ffmpeg") + os.pathsep + os.environ["PATH"]
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"

if sys.argv[1:2] == ["--get-model"]:  # before app is loaded: it switches downloading off
    sys.argv = ["get_model.py", *sys.argv[2:]]
    import get_model
    get_model.main()
elif sys.argv[1:2] == ["--make"]:  # for checking a build: notes for one video, no window
    import notes
    notes.make_notes(sys.argv[2], gpu=True)
else:
    import app
    app.main()
