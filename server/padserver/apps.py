"""Server-owned app catalog and safe app-id launching (M9)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from . import config

log = logging.getLogger(__name__)

EXAMPLE_APPS = (
    {"id": "notepad", "name": "Notepad", "target": "notepad.exe"},
    {"id": "calculator", "name": "Calculator", "target": "calc.exe"},
    {"id": "website", "name": "Wikipedia", "target": "https://www.wikipedia.org"},
)


@dataclass(frozen=True)
class AppEntry:
    id: str
    name: str
    target: str


class AppCatalog:
    """Reloads a local JSON array and exposes only its IDs and display names to phones."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else config.APPS_PATH
        self._lock = RLock()
        self._observed: bytes | None = None
        self._entries: dict[str, AppEntry] = {}
        self._refresh()

    def list_apps(self) -> list[dict[str, str]]:
        with self._lock:
            self._refresh_locked()
            return [{"id": item.id, "name": item.name} for item in self._entries.values()]

    def changed_apps(self) -> list[dict[str, str]] | None:
        with self._lock:
            if not self._refresh_locked():
                return None
            return [{"id": item.id, "name": item.name} for item in self._entries.values()]

    def launch(self, app_id: object) -> bool:
        with self._lock:
            self._refresh_locked()
            entry = self._entries.get(app_id) if isinstance(app_id, str) else None
        if entry is None:
            log.warning("refused unknown app id %r", app_id)
            return False

        startfile = getattr(os, "startfile", None)
        if startfile is None:
            log.error("could not launch configured app %r: os.startfile is unavailable", entry.id)
            return False
        try:
            startfile(entry.target)
        except OSError as exc:
            log.error("could not launch configured app %r: %s", entry.id, exc)
            return False
        log.info("launched configured app %r", entry.id)
        return True

    def _refresh(self) -> None:
        with self._lock:
            self._refresh_locked()

    def _refresh_locked(self) -> bool:
        try:
            source = self.path.read_bytes()
        except FileNotFoundError:
            self._create_example_file()
            try:
                source = self.path.read_bytes()
            except OSError as exc:
                log.error("could not read the app list at %s: %s", self.path, exc)
                return False
        except OSError as exc:
            log.error("could not read the app list at %s: %s", self.path, exc)
            return False

        if source == self._observed:
            return False
        self._observed = source

        try:
            raw_entries = json.loads(source.decode("utf-8"))
            if not isinstance(raw_entries, list):
                raise ValueError("the top-level JSON value must be an array")
            entries: dict[str, AppEntry] = {}
            for index, value in enumerate(raw_entries):
                if not isinstance(value, dict):
                    raise ValueError(f"entry {index + 1} must be an object")
                app_id, name, target = value.get("id"), value.get("name"), value.get("target")
                if not all(isinstance(item, str) and item.strip() for item in (app_id, name, target)):
                    raise ValueError(f"entry {index + 1} needs non-empty id, name and target strings")
                if app_id in entries:
                    raise ValueError(f"duplicate app id {app_id!r}")
                entries[app_id] = AppEntry(app_id, name, target)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            log.error("ignored invalid app list at %s; keeping the last valid list: %s", self.path, exc)
            return False

        self._entries = entries
        log.info("loaded %d configured apps from %s", len(entries), self.path)
        return True

    def _create_example_file(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("x", encoding="utf-8") as file:
                json.dump(list(EXAMPLE_APPS), file, indent=2)
                file.write("\n")
            log.info("created example app list at %s", self.path)
        except FileExistsError:
            pass
        except OSError as exc:
            log.error("could not create the example app list at %s: %s", self.path, exc)
