"""What was made before: each link or video, and the file made from it."""
import contextlib
import json
import time

LIMIT = 50  # entries kept


def data(folder):
    """The app's own files, kept apart from what it makes."""
    return folder / "data"


def tidy(folder):
    """Moves in the files an earlier version left beside the results. Nothing newer is overwritten."""
    for name in ("settings.json", "history.json", "history.damaged.json"):
        old, new = folder / name, data(folder) / name
        with contextlib.suppress(OSError):
            if old.is_file() and not new.exists():
                new.parent.mkdir(exist_ok=True)
                old.replace(new)


def history(folder):
    """Past links and videos, newest first. A damaged file is set aside so it is not overwritten."""
    file = data(folder) / "history.json"
    try:
        entries = json.loads(file.read_text(encoding="utf-8"))
        return [e for e in entries if isinstance(e, dict) and isinstance(e.get("link"), str)
                and isinstance(e.get("notes"), str)]
    except OSError:  # not there yet, or not allowed
        return []
    except (ValueError, TypeError):
        with contextlib.suppress(OSError):
            file.replace(data(folder) / "history.damaged.json")
        return []


def remember(folder, link, notes):
    """A history that cannot be saved is left unsaved: the notes themselves are already written."""
    with contextlib.suppress(OSError):
        data(folder).mkdir(parents=True, exist_ok=True)
        kept = [e for e in history(folder) if e["link"] != link]
        kept.insert(0, {"link": link, "notes": str(notes), "when": time.strftime("%Y-%m-%d %H:%M")})
        (data(folder) / "history.json").write_text(json.dumps(kept[:LIMIT], indent=1), encoding="utf-8")


def forget(folder):
    """Empties the list. The notes and videos stay."""
    with contextlib.suppress(OSError):
        (data(folder) / "history.json").unlink(missing_ok=True)
