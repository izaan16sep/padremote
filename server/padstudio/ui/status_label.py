from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel

from ..ipc import IpcClient


class StatusLabel(QLabel):
    def __init__(self, client: IpcClient, auto_refresh: bool = True) -> None:
        super().__init__("Connecting...")
        self.client = client
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        if auto_refresh:
            self.timer.start(1000)
            self.refresh()

    def refresh(self) -> None:
        try:
            status = self.client.request({"t": "status"})
            if status.get("ok"):
                phone = "connected" if status.get("phone_connected") else "waiting"
                self.setText(f"{status.get('pc', 'PC')}  |  Phone {phone}")
                return
        except (OSError, ValueError):
            pass
        self.setText("Server unavailable")
