"""Where the built program starts. From source, app.py is run directly."""
import os
import sys

import home

# A program with no console starts with no output streams, and the downloaders write to both. When another
# program is reading this one's output, the streams were handed over and only need opening.
for name, number in (("stdout", 1), ("stderr", 2)):
    if getattr(sys, name) is None:
        try:
            stream = open(number, "w", encoding="utf-8", errors="replace", closefd=False)
        except OSError:
            stream = open(os.devnull, "w")
        setattr(sys, name, stream)

if home.FROZEN:
    os.environ["PATH"] = str(home.HOME / "ffmpeg") + os.pathsep + os.environ["PATH"]
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"

if sys.argv[1:2] == ["--get-model"]:  # before app is loaded: it switches downloading off
    sys.argv = ["get_model.py", *sys.argv[2:]]
    import get_model
    get_model.main()
elif sys.argv[1:2] == ["--fetch"]:  # only in a build that has link pasting
    import links
    links.downloader(sys.argv[2:])
elif sys.argv[1:2] == ["--make"]:  # for checking a build: notes for one file, no window. A language code translates
    import notes
    extras = {"target": sys.argv[3]} if sys.argv[3:] else {}
    try:
        import localai
        extras.update(localai.extras(notes.FOLDER, True))
    except ImportError:  # the public copy
        pass
    notes.make_notes(sys.argv[2], lambda text, *values: print(text.format(*values), flush=True), gpu=True, **extras)
else:
    import app
    app.main()
