from __future__ import annotations

from queue import Queue
from threading import Thread
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ...core.shelf import FileShelf, metadata_for_paths


class ShelfWorker(QObject):
    """Owns shelf.json off the UI thread; paths only, contents never read."""

    result = Signal(str, object)

    def __init__(self, path: Path) -> None:
        super().__init__()
        self._queue: Queue = Queue()
        Thread(
            target=self._run,
            args=(path,),
            name="padstudio-island-shelf",
            daemon=True,
        ).start()

    def add(self, path: str) -> None:
        self._queue.put(("add", path))

    def remove(self, path: str) -> None:
        self._queue.put(("remove", path))

    def refresh(self) -> None:
        self._queue.put(("refresh", None))

    def stop(self) -> None:
        self._queue.put(None)

    def _emit_items(self, shelf: FileShelf) -> None:
        self.result.emit("items", metadata_for_paths(list(shelf.paths)))

    def _run(self, path: Path) -> None:
        try:
            shelf = FileShelf(path)
        except OSError as exc:
            self.result.emit("error", str(exc))
            return
        self._emit_items(shelf)
        while True:
            request = self._queue.get()
            if request is None:
                return
            action, value = request
            try:
                if action == "add":
                    shelf.add(value)
                elif action == "remove":
                    shelf.remove(value)
            except (OSError, ValueError) as exc:
                self.result.emit("error", str(exc))
                continue
            self._emit_items(shelf)
