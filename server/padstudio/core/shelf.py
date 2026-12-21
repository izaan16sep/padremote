from __future__ import annotations

import json
from pathlib import Path

from padserver import config


_IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".ico",
}
_AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma",
}
_VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv",
}


def icon_for_path(path: Path, *, is_dir: bool) -> str:
    """Choose an existing Lucide icon name by extension only."""
    if is_dir:
        return "folder-down"
    extension = path.suffix.lower()
    if extension in _IMAGE_EXTENSIONS:
        return "image"
    if extension in _AUDIO_EXTENSIONS:
        return "music"
    if extension in _VIDEO_EXTENSIONS:
        return "clapperboard"
    return "app-window"


def metadata_for_paths(paths: list[str]) -> list[dict[str, object]]:
    """Stat paths off the UI thread; file contents are never read."""
    items: list[dict[str, object]] = []
    for raw in paths:
        if not isinstance(raw, str) or not raw:
            continue
        path = Path(raw)
        try:
            exists = path.exists()
            is_dir = bool(exists and path.is_dir())
        except OSError:
            exists = False
            is_dir = False
        items.append({
            "path": raw,
            "name": path.name or raw,
            "icon": icon_for_path(path, is_dir=is_dir),
            "missing": not exists,
            "is_dir": is_dir,
        })
    return items


class FileShelf:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.paths: list[str] = self._load()

    def add(self, path: str) -> bool:
        clean = str(Path(path))
        if not clean or clean in self.paths:
            return False
        self.paths.insert(0, clean)
        del self.paths[config.ISLAND_SHELF_MAX_ITEMS:]
        self._save()
        return True

    def remove(self, path: str) -> bool:
        if path not in self.paths:
            return False
        self.paths.remove(path)
        self._save()
        return True

    def clear(self) -> None:
        self.paths.clear()
        self._save()

    def _load(self) -> list[str]:
        if not self.path.exists():
            return []
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        if not isinstance(value, list):
            return []
        return [
            item for item in value
            if isinstance(item, str)
        ][:config.ISLAND_SHELF_MAX_ITEMS]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.paths), encoding="utf-8")
        temporary.replace(self.path)
