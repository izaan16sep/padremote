from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from ...core.island_state import PointerActivity
from .models import MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot


class Hub(QObject):
    snapshot_changed = Signal(object)

    def __init__(self, worker) -> None:
        super().__init__()
        self.worker = worker
        self.visible = False
        self.snapshot = Snapshot(
            PhoneSnapshot(), MediaSnapshot(), SystemSnapshot()
        )
        self.pointer_activity = PointerActivity()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.worker.result.connect(self._handle)
        self._pending: list[str] = []

    def show(self) -> None:
        if self.visible:
            return
        self.visible = True
        self.timer.start(1000)
        self._poll()

    def hide(self) -> None:
        self.visible = False
        self.timer.stop()

    def _poll(self) -> None:
        if not self.visible or self._pending:
            return
        for kind in ("status", "now", "widgets"):
            self._pending.append(kind)
            self.worker.request({"t": kind})

    def _handle(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        kind = self._pending.pop(0) if self._pending else ""
        phone = self.snapshot.phone
        media = self.snapshot.media
        system = self.snapshot.system
        pad_active = self.snapshot.pad_active
        if kind == "status":
            now = time.monotonic()
            self.pointer_activity.observe(response.get("move_packets"), now)
            pad_active = self.pointer_activity.is_active(now)
            phone = PhoneSnapshot(
                connected=response.get("phone_connected") is True,
                name=str(response.get("phone_name") or ""),
                pairing=response.get("pairing_active") is True,
                available=response.get("ok") is True,
            )
        elif kind == "now":
            media = MediaSnapshot(
                title=str(response.get("title", "")),
                artist=str(response.get("artist", "")),
                track_id=str(response.get("track_id", "")),
                status=str(response.get("status", "stopped")),
                position_ms=int(response.get("pos", 0)),
                duration_ms=int(response.get("dur", 0)),
                volume=int(response.get("vol", 50)),
                art=str(response.get("art", "")),
                available=response.get("ok") is True,
            )
        elif kind == "widgets":
            system = SystemSnapshot(
                cpu=response.get("cpu"),
                ram=response.get("ram"),
                gpu=response.get("gpu"),
                battery=response.get("battery"),
                network=response.get("network"),
            )
        self.snapshot = Snapshot(
            phone, media, system,
            pairing_open=phone.pairing,
            pad_active=pad_active,
            fullscreen=self.snapshot.fullscreen,
        )
        self.snapshot_changed.emit(self.snapshot)
