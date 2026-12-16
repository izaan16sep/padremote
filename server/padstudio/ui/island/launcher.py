from __future__ import annotations

from queue import Queue
from threading import Thread

from PySide6.QtCore import QObject, Signal

from ...core.runner import Runner


class LaunchWorker(QObject):
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._queue: Queue[list[str] | None] = Queue()
        Thread(
            target=self._run,
            name="padstudio-island-launcher",
            daemon=True,
        ).start()

    def start(self, argv: list[str]) -> None:
        self._queue.put(list(argv))

    def stop(self) -> None:
        self._queue.put(None)

    def _run(self) -> None:
        while True:
            argv = self._queue.get()
            if argv is None:
                return
            try:
                Runner().start(argv)
            except (OSError, ValueError) as exc:
                self.failed.emit(str(exc))
