from __future__ import annotations

from queue import Queue
from threading import Thread

from PySide6.QtCore import QObject, Signal

from ..metrics import UI_IPC_TIMEOUT_S


class IpcWorker(QObject):
    result = Signal(object)

    def __init__(self, client) -> None:
        super().__init__()
        self.client = client
        self.queue: Queue = Queue()
        Thread(
            target=self._run,
            name="padstudio-ipc-worker",
            daemon=True,
        ).start()

    def request(self, message: dict) -> None:
        self.queue.put(message)

    def stop(self) -> None:
        self.queue.put(None)

    def _run(self) -> None:
        while True:
            message = self.queue.get()
            if message is None:
                return
            try:
                response = self.client.request(
                    message, timeout=UI_IPC_TIMEOUT_S
                )
            except (OSError, ValueError, TimeoutError):
                response = {"ok": False, "error": "IPC unavailable"}
            self.result.emit(response)
