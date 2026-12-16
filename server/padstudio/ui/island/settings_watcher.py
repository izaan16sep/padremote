from __future__ import annotations

import logging
from pathlib import Path
from threading import Event, Thread

from PySide6.QtCore import QObject, Signal

from ...core.settings import SettingsStore
from ..metrics import ISLAND_MILLISECONDS_PER_SECOND

log = logging.getLogger(__name__)


class SettingsWatcher(QObject):
    changed = Signal(object)

    def __init__(
        self,
        path: Path,
        *,
        interval_ms: int = ISLAND_MILLISECONDS_PER_SECOND,
    ) -> None:
        super().__init__()
        self.path = Path(path)
        self.interval_ms = max(1, interval_ms)
        self._stop = Event()
        self._thread = Thread(
            target=self._watch,
            name="padstudio-island-settings",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _watch(self) -> None:
        interval = self.interval_ms / ISLAND_MILLISECONDS_PER_SECOND
        signature = None
        while not self._stop.wait(interval):
            try:
                details = self.path.stat()
            except FileNotFoundError:
                signature = None
                continue
            except OSError as exc:
                log.warning("Island settings watch failed: %s", exc)
                continue
            current = (details.st_mtime_ns, details.st_size)
            if current == signature:
                continue
            signature = current
            store = SettingsStore(self.path)
            self.changed.emit(store.load())
