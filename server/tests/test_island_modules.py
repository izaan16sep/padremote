from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from padstudio.ui.island.modules import NowModule, PhoneModule, SystemModule
from padstudio.ui.island.state import PeekRequest
from padstudio.ui.services.models import (
    MediaSnapshot,
    PhoneSnapshot,
    Snapshot,
    SystemSnapshot,
)


class FakeWorker(QObject):
    result = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.requests = []

    def request(self, message: dict) -> None:
        self.requests.append(message)


class IslandModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_phone_glance_and_peek_priorities(self):
        clock = [10.0]
        phone = PhoneModule(now=lambda: clock[0])
        waiting = Snapshot(
            PhoneSnapshot(connected=False, available=True),
            MediaSnapshot(),
            SystemSnapshot(),
        )
        phone.update_snapshot(waiting)
        self.assertEqual(phone.glance()[0:2], ("Waiting for phone", 5))

        connected = Snapshot(
            PhoneSnapshot(connected=True, available=True),
            MediaSnapshot(),
            SystemSnapshot(),
        )
        phone.update_snapshot(connected)
        self.assertEqual(phone.glance()[1], 80)
        self.assertEqual(
            phone.peek_request(waiting, connected),
            PeekRequest("phone", 80, 3000),
        )
        clock[0] += 3
        pairing = Snapshot(
            PhoneSnapshot(connected=True, pairing=True, available=True),
            MediaSnapshot(),
            SystemSnapshot(),
            pairing_open=True,
        )
        phone.update_snapshot(pairing)
        self.assertEqual(phone.glance()[1], 20)
        self.assertEqual(
            phone.peek_request(connected, pairing),
            PeekRequest("phone", 20, None),
        )

    def test_phone_pair_button_opens_studio_phone_page(self):
        phone = PhoneModule()
        snapshot = Snapshot(
            PhoneSnapshot(available=True),
            MediaSnapshot(),
            SystemSnapshot(),
        )
        phone.update_snapshot(snapshot)
        opened = []
        phone.open_phone_page.connect(lambda: opened.append(True))
        phone.pair_button.click()
        self.assertEqual(opened, [True])
        pairing = Snapshot(
            PhoneSnapshot(available=True, pairing=True),
            MediaSnapshot(),
            SystemSnapshot(),
            pairing_open=True,
        )
        phone.update_snapshot(pairing)
        self.assertEqual(phone.pair_button.text(), "Stop pairing")

    def test_now_glance_track_change_and_media_controls(self):
        worker = FakeWorker()
        now = NowModule(worker)
        before = Snapshot(
            PhoneSnapshot(),
            MediaSnapshot(
                title="Track one",
                artist="Artist",
                status="playing",
                duration_ms=1000,
                track_id="one",
                available=True,
            ),
            SystemSnapshot(),
        )
        after = Snapshot(
            PhoneSnapshot(),
            MediaSnapshot(
                title="Track two",
                artist="Artist",
                status="playing",
                track_id="two",
                available=True,
            ),
            SystemSnapshot(),
        )
        now.update_snapshot(before)
        self.assertEqual(now.glance()[0:2], ("Track one", 60))
        self.assertEqual(
            now.peek_request(before, after),
            PeekRequest("now", 60, 4000),
        )
        now._media("next")
        self.assertEqual(worker.requests[-1], {"t": "media", "a": "next"})
        now.seek.setValue(250)
        now._seek()
        self.assertEqual(
            worker.requests[-1],
            {"t": "media", "a": "seek", "pos": 250},
        )

    def test_system_glance_and_missing_or_invalid_values(self):
        system = SystemModule()
        snapshot = Snapshot(
            PhoneSnapshot(),
            MediaSnapshot(),
            SystemSnapshot(cpu=27.0, ram=48.0, gpu=float("nan")),
        )
        self.assertEqual(
            system.glance(snapshot),
            ("CPU 27%", 10, "S"),
        )
        system.update_snapshot(snapshot)
        self.assertEqual(system.bars["cpu"].value(), 27)
        self.assertEqual(system.bars["gpu"].format(), "Not available")
        empty = Snapshot(
            PhoneSnapshot(), MediaSnapshot(), SystemSnapshot(),
        )
        self.assertEqual(system.glance(empty)[0], "CPU Not available")
        self.assertIsNone(system.peek_request(empty, empty))

    def test_hub_maps_status_media_and_system_without_ui_ipc(self):
        from padstudio.ui.services.hub import Hub

        class FakeSignal:
            def connect(self, _callback) -> None:
                pass

        class Worker:
            result = FakeSignal()

            def __init__(self) -> None:
                self.requests = []

            def request(self, message: dict) -> None:
                self.requests.append(message)

        worker = Worker()
        hub = Hub(worker)
        hub._pending = ["status", "now", "widgets"]
        hub._handle({
            "ok": True,
            "phone_connected": True,
            "phone_name": "Test phone",
            "pairing_active": True,
            "move_packets": 1,
        })
        self.assertTrue(hub.snapshot.phone.connected)
        self.assertTrue(hub.snapshot.pairing_open)
        self.assertTrue(hub.snapshot.pad_active)
        hub._handle({
            "ok": True,
            "title": "Track",
            "artist": "Artist",
            "track_id": "track-id",
            "status": "playing",
            "pos": 1000,
            "dur": 4000,
            "vol": 20,
            "art": "",
        })
        self.assertTrue(hub.snapshot.media.available)
        self.assertEqual(hub.snapshot.media.track_id, "track-id")
        self.assertEqual(hub.snapshot.media.position_ms, 1000)
        hub._handle({"ok": True, "cpu": 25, "ram": 50, "gpu": None})
        self.assertEqual(hub.snapshot.system.cpu, 25)
        self.assertEqual(worker.requests, [])


if __name__ == "__main__":
    unittest.main()
