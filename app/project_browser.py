"""Directory-only navigation on this PC for selecting an OpenCode project remotely."""
import os
from pathlib import Path

from app.paths import PROJECT


def locations():
    drives = os.listdrives() if os.name == "nt" else ["/"]
    shortcuts = [("Arbeitsbereiche", PROJECT / "workspaces"),
                 ("Desktop", Path.home() / "Desktop"),
                 ("GitHub-Projekte", Path("C:/Projects/GitHub"))]
    return {"drives": [{"name": p, "path": p} for p in drives],
            "shortcuts": [{"name": name, "path": str(p.resolve())} for name, p in shortcuts if p.is_dir()]}


def directories(value=None, show_hidden=False):
    roots = locations()
    if not value:
        return dict(roots, path=None, name="Dieser PC", parent=None, ancestors=[], entries=[], hidden=show_hidden)
    path = Path(str(value))
    if not path.is_absolute() or str(path).startswith(("\\\\.\\", "\\\\?\\")):
        raise ValueError("Bitte einen absoluten Ordnerpfad auswählen.")
    try:
        path = path.resolve(strict=True)
        if not path.is_dir():
            raise ValueError("Der ausgewählte Pfad ist kein Ordner.")
        entries = []
        with os.scandir(path) as children:
            for child in children:
                try:
                    if not child.is_dir():
                        continue
                    hidden = child.name.startswith(".")
                    if os.name == "nt":
                        hidden = hidden or bool(child.stat(follow_symlinks=False).st_file_attributes & 0x6)
                    if hidden and not show_hidden:
                        continue
                    entries.append({"name": child.name, "path": str(path / child.name)})
                except OSError:
                    continue
    except PermissionError as exc:
        raise ValueError("Auf diesen Ordner hat OpenGym keinen Zugriff.") from exc
    except OSError as exc:
        raise ValueError("Der Ordner ist nicht verfügbar. Prüfe Laufwerk und Pfad.") from exc
    ancestors = list(reversed(path.parents)) + [path]
    return dict(roots, path=str(path), name=path.name or str(path),
                parent=str(path.parent) if path.parent != path else None,
                ancestors=[{"name": p.name or str(p), "path": str(p)} for p in ancestors],
                entries=sorted(entries, key=lambda p: p["name"].casefold()), hidden=show_hidden)
