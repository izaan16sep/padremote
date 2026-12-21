from __future__ import annotations

from queue import Queue
from threading import Thread

from PySide6.QtCore import QObject, Signal

from ...core.runner import Runner
from ...winapi.launcher import open_path


class LaunchWorker(QObject):
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._queue: Queue[object] = Queue()
        Thread(
            target=self._run,
            name="padstudio-island-launcher",
            daemon=True,
        ).start()

    def start(self, argv: list[str]) -> None:
        self._queue.put(("argv", list(argv)))

    def start_path(self, path: str) -> None:
        self._queue.put(("path", path))

    def stop(self) -> None:
        self._queue.put(None)

    def _run(self) -> None:
        while True:
            request = self._queue.get()
            if request is None:
                return
            kind, value = request
            if kind == "path":
                if not open_path(value):
                    self.failed.emit("Could not open the selected Start Menu shortcut.")
                continue
            try:
                Runner().start(value)
            except (OSError, ValueError) as exc:
                self.failed.emit(str(exc))
