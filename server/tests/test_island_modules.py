from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, QDateTime, QObject, QTime, Signal
from PySide6.QtWidgets import QApplication

from padstudio.core.settings import SettingsStore
from padstudio.ui.island.modules import (
    AppsModule,
    ClipboardModule,
    ControlsModule,
    HomeModule,
    NowModule,
    PhoneModule,
    SettingsModule,
    ShelfModule,
    SystemModule,
    TimersModule,
)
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


class FakeAudio:
    def __init__(self) -> None:
        self.volumes: list[int] = []
        self.mutes: list[bool] = []

    def set_volume(self, value: int) -> None:
        self.volumes.append(value)

    def set_mute(self, muted: bool) -> None:
        self.mutes.append(muted)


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

    def test_home_module_formats_locale_clock_and_system_status(self):
        wall = QDateTime(QDate(2026, 12, 21), QTime(10, 30, 15))
        home = HomeModule(clock=lambda: wall)
        try:
            self.assertEqual(home.next_delay_ms(), 45_000)
            self.assertEqual(home.minute_timer.interval(), 45_000)
            self.assertFalse(home.second_timer.isActive())
            home.update_snapshot(Snapshot(
                PhoneSnapshot(connected=True, available=True),
                MediaSnapshot(),
                SystemSnapshot(
                    cpu=27, ram=48, gpu=float("nan"),
                    battery=75, network=True,
                ),
            ))
            self.assertTrue(home.clock.text())
            self.assertTrue(home.date.text())
            self.assertIn("Phone connected", home.status.text())
            self.assertFalse(home.battery.isHidden())
            self.assertIn("75%", home.battery.text())
            self.assertIn("CPU 27%", home.system.text())
            self.assertIn("Memory 48%", home.system.text())
            self.assertEqual(home.glance()[1], 10)
            from padstudio.ui.metrics import ISLAND_PAGE_HEIGHTS
            self.assertEqual(home.preferred_height(), ISLAND_PAGE_HEIGHTS["home"])
            home.update_snapshot(Snapshot(
                PhoneSnapshot(connected=False, available=True),
                MediaSnapshot(),
                SystemSnapshot(),
            ))
            self.assertTrue(home.battery.isHidden())
            self.assertEqual(home.battery.text(), "")
            self.assertIn("Waiting", home.status.text())
        finally:
            home.stop()

    def test_controls_module_uses_existing_media_actions_and_read_only_brightness(self):
        clock = [10.0]
        worker = FakeWorker()
        audio = FakeAudio()
        controls = ControlsModule(worker, now=lambda: clock[0], audio=audio)
        controls.set_volume(62, muted=True)
        self.assertEqual(controls.volume_slider.value(), 62)
        self.assertEqual(controls.mute.text(), "Unmute")
        self.assertEqual(controls.volume_glyph.name, "volume-x")
        controls._send_volume(62)
        self.assertEqual(audio.volumes[-1], 62)
        controls._toggle_mute()
        self.assertEqual(audio.mutes[-1], False)
        self.assertEqual(controls.mute.text(), "Mute")
        controls._media("next")
        self.assertEqual(worker.requests[-1], {"t": "media", "a": "next"})
        self.assertEqual(controls.brightness_label.text(), "Brightness can be shown but not changed")
        self.assertFalse(controls.brightness.isEnabled())
        controls.set_brightness(81)
        self.assertEqual(controls.brightness.value(), 81)
        self.assertEqual(controls.brightness_value.text(), "81%")
        controls.set_brightness(None)
        self.assertEqual(controls.brightness_value.text(), "Not available")

        before = Snapshot(PhoneSnapshot(), MediaSnapshot(volume=30), SystemSnapshot())
        after = Snapshot(PhoneSnapshot(), MediaSnapshot(volume=40), SystemSnapshot())
        self.assertEqual(
            controls.peek_request(before, after),
            PeekRequest("controls", 20, 1600),
        )

        # Drag updates are throttled to 10 per second and flushed on release.
        audio.volumes.clear()
        controls.volume_slider.setValue(30)
        self.assertEqual(audio.volumes, [30])
        self.assertEqual(controls.glance()[1], 20)
        clock[0] = 10.05
        controls.volume_slider.setValue(40)
        self.assertEqual(audio.volumes, [30])
        controls._flush_volume()
        self.assertEqual(audio.volumes, [30, 40])
        clock[0] = 10.06
        controls.volume_slider.setValue(50)
        controls._volume_released()
        self.assertEqual(audio.volumes, [30, 40, 50])
        clock[0] = 12.0
        self.assertEqual(controls.glance()[1], 0)
        controls.stop()

        worker_only = ControlsModule(FakeWorker())
        worker_only._send_volume(50)
        self.assertEqual(worker_only.worker.requests[-1], {"t": "media", "vol": 50})
        worker_only.stop()

    def test_apps_module_shows_tiles_or_empty_state_without_disk_reads(self):
        launched: list[str] = []
        apps = AppsModule(launch=launched.append)
        self.assertFalse(apps.empty_state.isHidden())
        self.assertTrue(apps.tiles_widget.isHidden())
        studio = []
        apps.open_studio_requested.connect(lambda: studio.append(True))
        apps.open_studio_button.click()
        self.assertEqual(studio, [True])
        apps.set_targets({
            "Notepad": r"C:\Start Menu\Notepad.lnk",
            "Calculator": r"C:\Start Menu\Calculator.lnk",
        })
        self.assertEqual(len(apps.tiles), 2)
        self.assertTrue(apps.empty_state.isHidden())
        self.assertEqual(apps.tiles[0].text(), "Notepad")
        apps.tiles[0].click()
        self.assertEqual(launched, [r"C:\Start Menu\Notepad.lnk"])
        many = {f"App {index}": rf"C:\Start Menu\App{index}.lnk" for index in range(12)}
        apps.set_targets(many)
        self.assertEqual(len(apps.targets), 8)
        self.assertEqual(len(apps.tiles), 8)
        apps.set_targets({})
        self.assertFalse(apps.empty_state.isHidden())

    def test_clipboard_module_requires_opt_in_and_clear_is_memory_only(self):
        written: list[str] = []
        clipboard = ClipboardModule(writer=lambda value: written.append(value) or True)
        self.assertFalse(clipboard.enabled)
        self.assertFalse(clipboard.off_state.isHidden())
        requests = []
        clipboard.enable_requested.connect(requests.append)
        clipboard.turn_on_button.click()
        self.assertEqual(requests, [True])
        self.assertFalse(clipboard.add_text("private"))
        clipboard.set_enabled(True)
        self.assertTrue(clipboard.add_text("private"))
        self.assertFalse(clipboard.add_text("secret", excluded=True))
        self.assertEqual(clipboard.history.items, ["private"])
        self.assertTrue(clipboard.add_text("x" * 120))
        self.assertEqual(clipboard.items.count(), 2)
        preview = clipboard.items.item(0).text()
        self.assertEqual(len(preview), 80)
        self.assertTrue(preview.endswith("…"))
        self.assertEqual(clipboard.history.items[0], "x" * 120)
        self.assertTrue(clipboard.toggle_pin("private"))
        self.assertTrue(clipboard.history.is_pinned("private"))
        clipboard._copy_item(clipboard.items.item(0))
        self.assertEqual(written, ["private"])
        clipboard.clear()
        self.assertFalse(clipboard.history.items)
        self.assertTrue(clipboard.items.isHidden())
        self.assertFalse(clipboard.empty_state.isHidden())
        clipboard.set_enabled(False)
        self.assertTrue(clipboard.content.isHidden())
        self.assertFalse(clipboard.off_state.isHidden())

    def test_settings_module_emits_quick_controls_without_enabling_modules(self):
        from padstudio.ui.island.styles import STYLE_IDS

        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            clock = [100.0]
            panel = SettingsModule(settings, now=lambda: clock[0])
            try:
                self.assertEqual(len(panel.style_buttons), 10)
                self.assertEqual(set(panel.style_buttons), set(STYLE_IDS))
                changed = []
                hidden = []
                studio = []
                panel.setting_changed.connect(
                    lambda key, value: changed.append((key, value))
                )
                panel.hide_requested.connect(lambda: hidden.append(True))
                panel.hidden_changed.connect(hidden.append)
                panel.open_studio_requested.connect(lambda: studio.append(True))
                panel.style_buttons["notch"].click()
                panel.scale_slider.setValue(125)
                panel.motion.buttons[2].click()
                panel.hide_button.click()
                panel.open_studio_button.click()
                self.assertIn(("island_style", "notch"), changed)
                self.assertIn(("island_scale", 125), changed)
                self.assertIn(("ui_reduce_motion", "off"), changed)
                self.assertEqual(hidden[0], True)
                self.assertEqual(hidden[1], True)
                self.assertTrue(panel.is_hidden())
                self.assertEqual(studio, [True])
                self.assertEqual(
                    settings.get("island_modules"),
                    ["phone", "now", "system"],
                )
                self.assertEqual(settings.get("island_scale"), 100)
                self.assertNotIn("island_hidden_until", settings.data)
                clock[0] = 100.0 + 3600.0
                self.assertFalse(panel.is_hidden())
            finally:
                panel.stop()

    def test_timers_module_uses_existing_timer_and_stopwatch(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            clock = [10.0]
            beeps = []
            timers = TimersModule(
                now=lambda: clock[0],
                settings=settings,
                beep=lambda: beeps.append(True),
            )
            try:
                self.assertFalse(timers.ticker.isActive())
                timers.toggle_stopwatch()
                self.assertTrue(timers.ticker.isActive())
                self.assertEqual(timers.glance()[1], 70)
                clock[0] = 12.0
                timers.toggle_stopwatch()
                self.assertFalse(timers.ticker.isActive())
                self.assertEqual(timers.stopwatch.elapsed(now=12.0), 2.0)
                self.assertEqual(timers.stopwatch_label.text(), "0:02")

                timers.set_countdown_minutes(5)
                timers.toggle_countdown()
                self.assertTrue(timers.ticker.isActive())
                clock[0] = 15.0
                timers._tick()
                self.assertEqual(timers.countdown_label.text(), "4:57")
                finished = []
                timers.timer_finished.connect(finished.append)
                clock[0] = 312.0
                timers._tick()
                self.assertFalse(timers.ticker.isActive())
                self.assertEqual(len(finished), 1)
                self.assertIn("Countdown finished", finished[0])
                self.assertEqual(timers.peek_text(), finished[0])
                self.assertEqual(beeps, [])
                self.assertEqual(
                    settings.get("island_timer_preset_minutes"), 5,
                )

                settings.set("island_timer_beep", True)
                timers.toggle_pomodoro()
                self.assertTrue(timers.ticker.isActive())
                self.assertEqual(timers.pomodoro.phase, "focus")
                clock[0] = 312.0 + 25 * 60
                timers._tick()
                self.assertEqual(timers.pomodoro.phase, "break")
                self.assertEqual(len(beeps), 1)
                self.assertTrue(timers.ticker.isActive())
                timers.reset_pomodoro()
                self.assertFalse(timers.ticker.isActive())
            finally:
                timers.stop()

    def test_shelf_module_emits_path_actions_without_reading_files(self):
        shelf = ShelfModule()
        self.assertTrue(shelf.accepts_drop)
        path = r"C:\Users\Public\Documents\notes.txt"
        missing = r"C:\Users\Public\Documents\gone.txt"
        opened = []
        removed = []
        shelf.open_requested.connect(opened.append)
        shelf.remove_requested.connect(removed.append)
        shelf.set_metadata([
            {
                "path": path, "name": "notes.txt", "icon": "app-window",
                "missing": False, "is_dir": False,
            },
            {
                "path": missing, "name": "gone.txt", "icon": "app-window",
                "missing": True, "is_dir": False,
            },
        ])
        self.assertEqual(len(shelf.rows), 2)
        self.assertIsNone(shelf.rows[0].missing_label)
        self.assertFalse(shelf.rows[0].open_button.isEnabled() is False)
        self.assertIsNotNone(shelf.rows[1].missing_label)
        self.assertEqual(shelf.rows[1].missing_label.text(), "Missing")
        self.assertFalse(shelf.rows[1].open_button.isEnabled())
        shelf.rows[0].open_button.click()
        shelf.rows[0].remove_button.click()
        self.assertEqual(opened, [path])
        self.assertEqual(removed, [path])
        shelf.set_paths([path])
        self.assertEqual(shelf.paths, [path])
        self.assertEqual(shelf.rows[0].open_button.text(), "notes.txt")
        shelf.set_metadata([])
        self.assertFalse(shelf.empty_state.isHidden())


if __name__ == "__main__":
    unittest.main()
