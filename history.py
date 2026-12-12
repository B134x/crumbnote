"""What was made before: each link or video, and the file made from it."""
import contextlib
import json
import time

LIMIT = 50  # entries kept


def history(folder):
    """Past links and videos, newest first. A damaged file is set aside so it is not overwritten."""
    file = folder / "history.json"
    try:
        entries = json.loads(file.read_text(encoding="utf-8"))
        return [e for e in entries if isinstance(e, dict) and isinstance(e.get("link"), str)
                and isinstance(e.get("notes"), str)]
    except OSError:  # not there yet, or not allowed
        return []
    except (ValueError, TypeError):
        with contextlib.suppress(OSError):
            file.replace(folder / "history.damaged.json")
        return []


def remember(folder, link, notes):
    """A history that cannot be saved is left unsaved: the notes themselves are already written."""
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        kept = [e for e in history(folder) if e["link"] != link]
        kept.insert(0, {"link": link, "notes": str(notes), "when": time.strftime("%Y-%m-%d %H:%M")})
        (folder / "history.json").write_text(json.dumps(kept[:LIMIT], indent=1), encoding="utf-8")


def forget(folder):
    """Empties the list. The notes and videos stay."""
    with contextlib.suppress(OSError):
        (folder / "history.json").unlink(missing_ok=True)
