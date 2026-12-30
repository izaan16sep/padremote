from __future__ import annotations

import getpass
import json

from PySide6.QtCore import QObject, QEventLoop, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..ui.metrics import STUDIO_COMMAND_DEFER_MS


MAX_COMMAND_BYTES = 64 * 1024


def studio_server_name(username: str | None = None) -> str:
    selected = getpass.getuser() if username is None else username
    if (
        not isinstance(selected, str)
        or not selected
        or any(char in selected for char in "\x00\r\n")
    ):
        raise ValueError("Invalid Windows user name for the Studio server.")
    return f"padstudio-{selected}"


class StudioCommandServer(QObject):
    def __init__(self, dispatcher, username: str | None = None, parent=None):
        super().__init__(parent)
        self.dispatcher = dispatcher
        self.server = QLocalServer(self)
        self.server.setSocketOptions(
            QLocalServer.SocketOption.UserAccessOption
        )
        self.name = studio_server_name(username)
        self.server.newConnection.connect(self._accept_connections)
        self._connection_timer = QTimer(self)
        self._connection_timer.setSingleShot(True)
        self._connection_timer.timeout.connect(self._drain_pending_connections)

    def listen(self) -> bool:
        return self.server.listen(self.name)

    def close(self) -> None:
        self.server.close()

    def _accept_connections(self) -> None:
        self._connection_timer.start(STUDIO_COMMAND_DEFER_MS)

    def _drain_pending_connections(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket is None:
                break
            socket.setProperty("command_buffer", bytearray())
            socket.readyRead.connect(
                lambda active=socket: self._read_commands(active)
            )
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                self._read_commands(socket)

    def _read_commands(self, socket: QLocalSocket) -> None:
        buffer = socket.property("command_buffer")
        if not isinstance(buffer, bytearray):
            buffer = bytearray()
        buffer.extend(bytes(socket.readAll()))
        if len(buffer) > MAX_COMMAND_BYTES and b"\n" not in buffer:
            self._write_response(socket, {"ok": False, "error": "Command too large."})
            socket.disconnectFromServer()
            return
        while b"\n" in buffer:
            line, _, remaining = buffer.partition(b"\n")
            buffer = bytearray(remaining)
            if len(line) > MAX_COMMAND_BYTES:
                response = {"ok": False, "error": "Command too large."}
            else:
                try:
                    command = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    response = {"ok": False, "error": "Invalid JSON command."}
                else:
                    response = self.dispatcher.dispatch(command)
            self._write_response(socket, response)
        socket.setProperty("command_buffer", buffer)

    @staticmethod
    def _write_response(socket: QLocalSocket, response: dict) -> None:
        payload = json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n"
        socket.write(payload)
        socket.flush()


def send_studio_command(
    command: dict,
    username: str | None = None,
    timeout_ms: int = 500,
) -> dict | None:
    socket = QLocalSocket()
    payload = json.dumps(command, ensure_ascii=False).encode("utf-8") + b"\n"
    loop = QEventLoop()
    timeout = QTimer()
    timeout.setSingleShot(True)
    received = bytearray()
    response: list[dict | None] = [None]

    def send() -> None:
        if socket.write(payload) != len(payload):
            loop.quit()
            return
        socket.flush()

    def read_response() -> None:
        received.extend(bytes(socket.readAll()))
        if b"\n" not in received:
            return
        line, _, _remaining = received.partition(b"\n")
        try:
            result = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            result = None
        if isinstance(result, dict):
            response[0] = result
        loop.quit()

    socket.connected.connect(send)
    socket.readyRead.connect(read_response)
    socket.errorOccurred.connect(lambda _error: loop.quit())
    timeout.timeout.connect(loop.quit)
    timeout.start(max(1, timeout_ms))
    socket.connectToServer(studio_server_name(username))
    loop.exec()
    socket.abort()
    return response[0]
