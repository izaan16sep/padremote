from __future__ import annotations

from queue import Queue
from threading import Event, Thread

from PySide6.QtCore import QObject, Signal

from ..metrics import UI_IPC_TIMEOUT_S

NO_CHANGE = object()


class IpcWorker(QObject):
    result = Signal(object)

    def __init__(self, client, *, jobs: dict | None = None) -> None:
        super().__init__()
        self.client = client
        self.jobs = dict(jobs or {})
        self.queue: Queue = Queue()
        Thread(
            target=self._run,
            name="padstudio-ipc-worker",
            daemon=True,
        ).start()

    def has_job(self, kind: str) -> bool:
        return kind in self.jobs

    def request(self, message: dict) -> None:
        self.queue.put(message)

    def prime(self, kinds, *, timeout: float = 5.0) -> dict:
        """Run local jobs once on the worker thread before the first poll.

        Imports and COM/WMI setup cost most of the first read. Doing it here
        keeps the 1 Hz poll cheap and the collapsed Island idle under R48.
        """
        selected = [kind for kind in kinds if kind in self.jobs]
        if not selected:
            return {}
        done = Event()
        values: dict = {}
        self.queue.put(("__prime__", selected, done, values))
        if not done.wait(timeout):
            return {}
        return values

    def stop(self) -> None:
        self.queue.put(None)

    def _run(self) -> None:
        while True:
            message = self.queue.get()
            if message is None:
                return
            if (
                isinstance(message, tuple)
                and len(message) == 4
                and message[0] == "__prime__"
            ):
                _, kinds, done, values = message
                for kind in kinds:
                    try:
                        value = self.jobs[kind]()
                        values[kind] = None if value is NO_CHANGE else value
                    except Exception:
                        values[kind] = None
                done.set()
                continue
            kind = message.get("t") if isinstance(message, dict) else None
            if kind in self.jobs:
                try:
                    value = self.jobs[kind]()
                    if value is NO_CHANGE:
                        continue
                    response = {
                        "ok": True, "t": kind, "value": value,
                    }
                except Exception:
                    response = {
                        "ok": False, "t": kind, "value": None,
                    }
                self.result.emit(response)
                continue
            try:
                response = self.client.request(
                    message, timeout=UI_IPC_TIMEOUT_S
                )
            except (OSError, ValueError, TimeoutError):
                response = {
                    "ok": False, "t": kind, "error": "IPC unavailable",
                }
            self.result.emit(response)
