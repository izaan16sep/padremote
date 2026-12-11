from __future__ import annotations

import json
from pathlib import Path


class FileShelf:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.paths: list[str] = self._load()

    def add(self, path: str) -> bool:
        clean = str(Path(path))
        if not clean or clean in self.paths:
            return False
        self.paths.insert(0, clean)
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
        return [item for item in value if isinstance(item, str)]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.paths), encoding="utf-8")
        temporary.replace(self.path)
