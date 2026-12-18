from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication
except ImportError:
    QObject = None
    Signal = None
    QApplication = None


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class StudioShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_router_builds_once_and_calls_lifecycle_in_order(self):
        from padstudio.ui.shell.pages import Page, PageSpec
        from padstudio.ui.shell.router import Router

        events = []
        counts = {"home": 0, "phone": 0}

        class TrackedPage(Page):
            def on_show(self):
                events.append(f"{self.page_id}:show")

            def on_hide(self):
                events.append(f"{self.page_id}:hide")

        def factory(page_id):
            def build():
                counts[page_id] += 1
                return TrackedPage(page_id)
            return build

        specs = (
            PageSpec("home", "home_title", "", "house", factory("home")),
            PageSpec("phone", "phone_title", "", "smartphone", factory("phone")),
        )
        router = Router(specs, reduced_motion=True)
        router.navigate("home")
        router.navigate("phone")
        router.navigate("home")
        self.assertEqual(counts, {"home": 1, "phone": 1})
        self.assertEqual(events, [
            "home:show", "home:hide", "phone:show",
            "phone:hide", "home:show",
        ])
        self.assertIsNotNone(router.go_back())
        self.assertEqual(router.current_id, "phone")

    def test_home_displays_connected_media_and_missing_system_sources(self):
        from padstudio.ui.pages.home import HomePage
        from padstudio.ui.services.models import (
            MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
        )

        class Settings:
            def get(self, key):
                return key == "island_enabled"

        page = HomePage(Settings(), lambda _page: None)
        page.update_snapshot(Snapshot(
            PhoneSnapshot(connected=True, available=True),
            MediaSnapshot(title="Example", artist="Artist", status="playing"),
            SystemSnapshot(cpu=27, ram=None, gpu=12),
        ))
        self.assertEqual(page.track_label.text(), "Example - Artist")
        self.assertEqual(page.phone_label.text(), "Phone connected")
        self.assertEqual(page._stat_labels["cpu"].text(), "27%")
        self.assertEqual(page._stat_labels["memory"].text(), "Not available")
        self.assertFalse(page._stats["memory"].isVisible())

    def test_phone_page_pairing_uses_worker_and_displays_pair_details(self):
        from padstudio.ui.pages.phone import PhonePage

        class Worker(QObject):
            result = Signal(object)

            def __init__(self):
                super().__init__()
                self.requests = []

            def request(self, message):
                self.requests.append(message)

        worker = Worker()
        page = PhonePage(worker)
        page._toggle_pairing()
        self.assertEqual(worker.requests, [{"t": "pair_open"}])
        worker.result.emit({
            "ok": True, "pairing_active": True, "host": "192.0.2.1",
            "port": 48650, "pin": "123456",
            "uri": "padremote://pair?host=192.0.2.1&port=48650&pin=123456",
        })
        self.app.processEvents()
        self.assertEqual(page.address.text(), "192.0.2.1")
        self.assertEqual(page.port.text(), "48650")
        self.assertEqual(page.pin.text(), "123456")
        self.assertEqual(page.pair_button.text(), "Stop pairing")

    def test_phone_page_tracks_pairing_and_server_availability(self):
        from padstudio.ui.pages.phone import PhonePage
        from padstudio.ui.services.models import (
            MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
        )

        class Worker(QObject):
            result = Signal(object)

            def request(self, _message):
                pass

        page = PhonePage(Worker())
        empty = Snapshot(PhoneSnapshot(), MediaSnapshot(), SystemSnapshot())
        page.update_snapshot(empty)
        self.assertFalse(page.pair_button.isEnabled())
        active = Snapshot(
            PhoneSnapshot(pairing=True, available=True),
            MediaSnapshot(), SystemSnapshot(),
        )
        page.update_snapshot(active)
        self.assertTrue(page.pair_button.isEnabled())
        self.assertEqual(page.pair_button.text(), "Stop pairing")
        page.update_snapshot(Snapshot(
            PhoneSnapshot(available=True), MediaSnapshot(), SystemSnapshot(),
        ))
        self.assertEqual(page.pair_button.text(), "Start pairing")

    def test_connection_pill_shows_its_status_dot(self):
        from padstudio.ui.kit.pill import Pill

        pill = Pill("Waiting for phone")
        pill.set_status("waiting")
        self.assertEqual(pill.text(), "Waiting for phone")
        self.assertFalse(pill.status_dot.isHidden())
        self.assertEqual(pill.status_dot.property("status"), "waiting")

    def test_sidebar_navigation_items_remain_tab_focusable(self):
        from PySide6.QtCore import Qt
        from padstudio.ui.shell.pages import PageSpec
        from padstudio.ui.shell.sidebar import Sidebar

        specs = (
            PageSpec("home", "home_title", "", "house", lambda: None),
            PageSpec(
                "settings", "settings_title", "", "settings", lambda: None,
                pinned_bottom=True,
            ),
        )
        theme_manager = SimpleNamespace(
            theme=SimpleNamespace(colors={"muted": "#808080"}),
        )
        sidebar = Sidebar(specs, theme_manager)
        sidebar.show()
        self.app.processEvents()

        self.assertTrue(all(
            button.focusPolicy() & Qt.FocusPolicy.TabFocus
            for button in sidebar._buttons.values()
        ))
        sidebar.close()

    def test_sidebar_navigation_style_is_unboxed_and_44dp(self):
        from pathlib import Path

        from padstudio.core.theme.qss import build_qss

        from padstudio.core.theme.library import LookLibrary
        from padstudio.ui.theme_manager import ThemeManager

        library = LookLibrary(
            Path(__file__).resolve().parents[1]
            / "padstudio" / "data" / "looks",
            Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks",
        )
        theme = ThemeManager(library).theme
        qss = build_qss(theme)
        self.assertIn('QPushButton[role="nav-item"] {', qss)
        self.assertIn("  border: none;", qss)
        self.assertIn("  min-height: 44px;", qss)
        self.assertIn("  max-height: 44px;", qss)

    def test_header_pills_wrap_at_narrow_window_width(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from padstudio.core.settings import SettingsStore
        from padstudio.core.theme.library import LookLibrary
        from padstudio.ui.pages.island import IslandPage
        from padstudio.ui.services.models import (
            MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
        )
        from padstudio.ui.shell.pages import Page
        from padstudio.ui.shell.window import StudioShell
        from padstudio.ui.theme_manager import ThemeManager

        class Hub(QObject):
            snapshot_changed = Signal(object)

            def __init__(self):
                super().__init__()
                self.snapshot = Snapshot(
                    PhoneSnapshot(), MediaSnapshot(), SystemSnapshot(),
                )

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings = SettingsStore(root / "settings.json")
            library = LookLibrary(
                Path(__file__).resolve().parents[1]
                / "padstudio" / "data" / "looks",
                root / "looks",
            )
            theme_manager = ThemeManager(library)
            theme_manager.apply("midnight")
            page_ids = (
                "home", "phone", "island", "looks", "widgets",
                "wallpapers", "tools", "scenes", "settings",
            )
            factories = {
                page_id: (lambda selected=page_id: Page(selected))
                for page_id in page_ids
            }
            factories["island"] = lambda: IslandPage(
                settings, theme_manager,
            )
            shell = StudioShell(
                settings, Hub(), theme_manager, factories,
                initial_page="island",
            )
            shell.show()
            self.app.processEvents()
            shell.resize(900, 700)
            self.app.processEvents()
            self.assertEqual(
                shell.header_layout.direction(),
                shell.header_layout.Direction.TopToBottom,
            )
            shell.resize(901, 700)
            self.app.processEvents()
            self.assertEqual(
                shell.header_layout.direction(),
                shell.header_layout.Direction.LeftToRight,
            )
            shell.close()

    def test_hub_does_not_report_pc_name_as_phone_name(self):
        from padstudio.ui.services.hub import Hub

        class Worker:
            class Result:
                def connect(self, _callback):
                    pass
            result = Result()

        hub = Hub(Worker())
        hub._pending.append("status")
        hub._handle({
            "ok": True, "phone_connected": True, "pc": "Desktop name",
        })
        self.assertTrue(hub.snapshot.phone.connected)
        self.assertEqual(hub.snapshot.phone.name, "")

    def test_windows_build_and_dark_title_bar_variants(self):
        from padstudio.winapi.osinfo import windows_build_number
        from padstudio.winapi.windowstyle import (
            apply_dark_title_bar, dark_title_bar_attributes,
        )

        self.assertIsNone(windows_build_number("linux"))
        self.assertEqual(
            windows_build_number(
                "win32", SimpleNamespace(build=19045),
            ),
            19045,
        )
        self.assertEqual(dark_title_bar_attributes(19045), (19, 20))
        self.assertEqual(dark_title_bar_attributes(22631), (20, 19))
        calls = []

        def fake_dwm(hwnd, attribute, value, size):
            calls.append((hwnd, attribute, size))
            return 0 if attribute == 20 else 1

        with patch("padstudio.winapi.windowstyle.sys.platform", "win32"):
            self.assertTrue(apply_dark_title_bar(
                SimpleNamespace(winId=lambda: 42), 22631, fake_dwm,
            ))
        self.assertEqual(calls, [(42, 20, 4)])


if __name__ == "__main__":
    unittest.main()
