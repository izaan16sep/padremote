from __future__ import annotations

import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ...metrics import (
    ISLAND_HIT,
    ISLAND_MILLISECONDS_PER_SECOND,
    ISLAND_PHONE_PEEK_DURATION_MS,
)
from ...services.models import PhoneSnapshot, Snapshot
from ...strings import text
from ..state import PeekRequest


class PhoneModule(QWidget):
    open_phone_page = Signal()

    def __init__(self, parent=None, now=time.monotonic) -> None:
        super().__init__(parent)
        self._now = now
        self.snapshot = PhoneSnapshot()
        self._pairing = False
        self._changed_until = 0.0
        self.status = QLabel(text("server_unavailable"))
        self.status.setAccessibleName(text("phone_title"))
        self.status.setAccessibleDescription(
            text("phone_island_status_description")
        )
        self.pair_button = QPushButton(text("phone_pair_start"))
        self.pair_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.pair_button.setAccessibleName(text("phone_pair_start"))
        self.pair_button.setAccessibleDescription(
            text("phone_pair_button_description")
        )
        self.pair_button.clicked.connect(self._toggle_pairing)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.status)
        layout.addWidget(self.pair_button)

    def glance(self) -> tuple[str, int, str]:
        if not self.snapshot.available:
            label = text("server_unavailable")
        else:
            label = text(
                "phone_connected" if self.snapshot.connected else "phone_waiting"
            )
        now = self._now()
        priority = (
            80 if now < self._changed_until
            else 20 if self.snapshot.pairing
            else 5
        )
        return label, priority, text("island_phone_icon")

    def update_snapshot(self, snapshot: Snapshot) -> None:
        previous = self.snapshot
        self.snapshot = snapshot.phone
        if (
            previous.available
            and self.snapshot.available
            and previous.connected != self.snapshot.connected
        ):
            self._changed_until = (
                self._now()
                + ISLAND_PHONE_PEEK_DURATION_MS
                / ISLAND_MILLISECONDS_PER_SECOND
            )
        self._pairing = snapshot.pairing_open
        label_key = "phone_pair_stop" if self._pairing else "phone_pair_start"
        self.pair_button.setText(text(label_key))
        self.pair_button.setAccessibleName(text(label_key))
        if not self.snapshot.available:
            status_key = "server_unavailable"
        elif self.snapshot.connected:
            status_key = "phone_connected"
        else:
            status_key = "phone_waiting"
        self.status.setText(text(status_key))

    @staticmethod
    def peek_request(previous: Snapshot, current: Snapshot) -> PeekRequest | None:
        before = previous.phone
        after = current.phone
        if before.available and after.available and before.connected != after.connected:
            return PeekRequest(
                "phone", 80, ISLAND_PHONE_PEEK_DURATION_MS,
            )
        if not previous.pairing_open and current.pairing_open:
            return PeekRequest("phone", 20, None)
        return None

    def _toggle_pairing(self) -> None:
        self.open_phone_page.emit()
