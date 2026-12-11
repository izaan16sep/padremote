from __future__ import annotations

import json
from pathlib import Path
from typing import Callable


class SettingsJournal:
    def __init__(self, path: Path) -> None:
        self.path = path

    def backup(self, key: str, old_value) -> None:
        entries = self._read()
        entries.setdefault(key, old_value)
        self._write(entries)

    def restore(self, key: str, restore: Callable[[object], bool | None]) -> bool:
        entries = self._read()
        if key not in entries:
            return False
        if restore(entries[key]) is False:
            return False
        del entries[key]
        if entries:
            self._write(entries)
        elif self.path.exists():
            self.path.unlink()
        return True

    def recover(self, restore: Callable[[str, object], bool | None]) -> None:
        entries = self._read()
        for key in entries:
            if not self.restore(
                key, lambda original, k=key: restore(k, original)
            ):
                raise RuntimeError(f"Could not restore guarded setting: {key}")

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(f"Could not read settings recovery journal: {self.path}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"Invalid settings recovery journal: {self.path}")
        return value

    def _write(self, entries: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(entries), encoding="utf-8")
        temp.replace(self.path)
