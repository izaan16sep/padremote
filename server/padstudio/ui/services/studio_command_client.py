from __future__ import annotations

import json

from PySide6.QtCore import QObject, QTimer
from PySide6.QtNetwork import QLocalSocket

from ...core.studio_server import (
    MAX_COMMAND_BYTES, studio_server_name,
)
from ..metrics import ISLAND_SCENES_COMMAND_TIMEOUT_MS


class StudioCommandClient(QObject):
    """Non-blocking K10 client; one local socket per request (R31)."""

    def __init__(self, username: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.username = username
        self._requests: dict[object, dict] = {}

    def request(
        self,
        command: dict,
        callback,
        *,
        timeout_ms: int = ISLAND_SCENES_COMMAND_TIMEOUT_MS,
    ) -> None:
        token = object()
        socket = QLocalSocket(self)
        timer = QTimer(self)
        timer.setSingleShot(True)
        buffer = bytearray()
        state = {
            "done": False,
            "socket": socket,
            "timer": timer,
        }
        self._requests[token] = state

        def finish(result: dict) -> None:
            if state["done"]:
                return
            state["done"] = True
            timer.stop()
            self._requests.pop(token, None)
            try:
                socket.abort()
            except Exception:
                pass
            socket.deleteLater()
            timer.deleteLater()
            if callback is not None:
                callback(result)

        def fail(message: str, *, unavailable=False, timeout=False) -> None:
            finish({
                "ok": False,
                "error": message,
                "msg": message,
                "unavailable": unavailable,
                "timeout": timeout,
            })

        def send() -> None:
            try:
                payload = (
                    json.dumps(command, ensure_ascii=False).encode("utf-8")
                    + b"\n"
                )
            except (TypeError, ValueError):
                fail("Command is invalid.")
                return
            if len(payload) > MAX_COMMAND_BYTES:
                fail("Command too large.")
                return
            if socket.write(payload) != len(payload):
                fail("Studio isn't running.", unavailable=True)
                return
            socket.flush()

        def read_response() -> None:
            buffer.extend(bytes(socket.readAll()))
            if len(buffer) > MAX_COMMAND_BYTES and b"\n" not in buffer:
                fail("Studio reply was too large.")
                return
            if b"\n" not in buffer:
                return
            line, _, _remaining = buffer.partition(b"\n")
            if len(line) > MAX_COMMAND_BYTES:
                fail("Studio reply was too large.")
                return
            try:
                result = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                fail("Studio sent an invalid reply.")
                return
            if not isinstance(result, dict):
                fail("Studio sent an invalid reply.")
                return
            finish(result)

        def failed(_error) -> None:
            fail("Studio isn't running.", unavailable=True)

        def timed_out() -> None:
            fail("Studio didn't reply in time.", timeout=True)

        socket.connected.connect(send)
        socket.readyRead.connect(read_response)
        socket.errorOccurred.connect(failed)
        timer.timeout.connect(timed_out)
        timer.start(max(1, int(timeout_ms)))
        socket.connectToServer(studio_server_name(self.username))

    def cancel_all(self) -> None:
        for state in list(self._requests.values()):
            if state["done"]:
                continue
            state["done"] = True
            state["timer"].stop()
            try:
                state["socket"].abort()
            except Exception:
                pass
            state["socket"].deleteLater()
            state["timer"].deleteLater()
        self._requests.clear()
