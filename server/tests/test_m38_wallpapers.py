from __future__ import annotations

import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from padserver import config
from padstudio.adapters.base import AdapterResult
from padstudio.core.settings import DEFAULTS, SettingsStore, migrate_settings
from padstudio.core.theme.library import LookLibrary
from padstudio.core.wallpapers import WallpaperLibrary
from padstudio.ipc import IpcClient
from padstudio.native.guarded import create_native_settings
from padstudio.ui.kit.screen_map import ScreenMap
from padstudio.ui.pages.wallpapers import WallpapersPage
from padstudio.ui.shell.pages import LegacyPage
from padstudio.ui.strings import text
from padstudio.ui.theme_manager import ThemeManager
from padstudio.winapi import native_settings

ROOT = Path(__file__).resolve().parents[1]


class FakeNativeSettings:
    def __init__(self) -> None:
        self.applied: list[tuple[str, object]] = []
        self.restore_calls = 0
        self.fail: set[str] = set()

    def apply(self, key: str, value: object) -> bool:
        self.applied.append((key, value))
        if key in self.fail:
            raise RuntimeError(f"denied {key}")
        return True

    def restore_all(self) -> None:
        self.restore_calls += 1


class FakeWallpaperAdapter:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls: list[tuple[str, int]] = []

    def control(self, action: str) -> AdapterResult:
        self.calls.append((action, threading.get_ident()))
        return AdapterResult(self.ok, "controlled" if self.ok else "engine refused")


class FakeWinReg:
    HKEY_CURRENT_USER = 1
    KEY_QUERY_VALUE = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self, values: dict | None = None) -> None:
        self.values = dict(values or {})

    def _key(self, path):
        store = self.values

        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        key = Key()
        key.path = path
        key.store = store
        return key

    def OpenKey(self, _root, path, _reserved=0, _access=0):
        return self._key(path)

    def CreateKeyEx(self, _root, path, _reserved=0, _access=0):
        return self._key(path)

    def QueryValueEx(self, key, name):
        marker = (key.path, name)
        if marker not in key.store:
            raise FileNotFoundError(name)
        return key.store[marker], self.REG_SZ

    def SetValueEx(self, key, name, _reserved, _kind, value):
        key.store[(key.path, name)] = value


class FakeUser32:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def SystemParametersInfoW(self, action, ui_param, _param, _flags):
        self.calls.append((action, ui_param))
        return True


def make_theme_manager(app) -> ThemeManager:
    tmp = Path(tempfile.mkdtemp(prefix="m38-wp-theme-"))
    manager = ThemeManager(LookLibrary(ROOT / "padstudio" / "data" / "looks", tmp))
    manager.attach(app)
    manager.apply("midnight")
    return manager


class FitModeWinApiTests(unittest.TestCase):
    def test_read_and_set_fit_mode_with_fake_registry(self):
        winreg = FakeWinReg()
        user32 = FakeUser32()
        desktop_key = r"Control Panel\Desktop"
        self.assertTrue(native_settings.set_fit_mode("fit", winreg, user32, platform="win32"))
        self.assertEqual(winreg.values[(desktop_key, "WallpaperStyle")], "6")
        self.assertEqual(winreg.values[(desktop_key, "TileWallpaper")], "0")
        self.assertEqual(native_settings.read_fit_mode(winreg, platform="win32"), "fit")
        self.assertTrue(user32.calls, "fit mode should refresh the desktop wallpaper")

        self.assertTrue(native_settings.set_fit_mode("tile", winreg, user32, platform="win32"))
        self.assertEqual(native_settings.read_fit_mode(winreg, platform="win32"), "tile")
        self.assertFalse(native_settings.set_fit_mode("bogus", winreg, user32, platform="win32"))

    def test_set_fit_mode_survives_user32_argument_error_after_registry_write(self):
        import ctypes
        winreg = FakeWinReg()
        desktop_key = r"Control Panel\Desktop"

        class BadUser32:
            def SystemParametersInfoW(self, *_args):
                raise ctypes.ArgumentError("bad pointer")

        self.assertTrue(native_settings.set_fit_mode(
            "span", winreg, BadUser32(), platform="win32",
        ))
        self.assertEqual(winreg.values[(desktop_key, "WallpaperStyle")], "22")
        self.assertEqual(winreg.values[(desktop_key, "TileWallpaper")], "0")
        self.assertEqual(native_settings.read_fit_mode(winreg, platform="win32"), "span")

    def test_non_windows_and_defaults_are_safe(self):
        self.assertEqual(native_settings.read_fit_mode(None, platform="linux"), "fill")
        self.assertFalse(native_settings.set_fit_mode("fit", None, None, platform="linux"))
        self.assertEqual(DEFAULTS["wallpaper_fit"], "fill")
        migrated = migrate_settings({"wallpaper_fit": "nope"})
        self.assertEqual(migrated["wallpaper_fit"], "fill")

    def test_guarded_native_settings_registers_wallpaper_fit(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(native_settings, "read_fit_mode", return_value="fill"), \
                patch.object(native_settings, "set_fit_mode", return_value=True) as setter:
            guarded = create_native_settings(Path(tmp) / "journal.json")
            self.assertIn("wallpaper_fit", guarded.handlers)
            self.assertTrue(guarded.apply("wallpaper_fit", "fit"))
            setter.assert_called_with("fit")
            guarded.restore_all()
            self.assertTrue(setter.called)


class WallpapersPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls._previous_palette = cls.app.palette()
        cls._previous_stylesheet = cls.app.styleSheet()
        cls._previous_theme_manager = ThemeManager._instance
        cls.theme_manager = make_theme_manager(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.theme_manager._cancel_dynamic()
        cls.app.setPalette(cls._previous_palette)
        cls.app.setStyleSheet(cls._previous_stylesheet)
        ThemeManager._instance = cls._previous_theme_manager
        cls.app.processEvents()

    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_obj.cleanup)
        self.tmp = Path(self.tmp_obj.name)
        self.images_dir = self.tmp / "wallpapers"
        self.images_dir.mkdir()
        from PIL import Image
        for name, rgb in (("alpha", (200, 40, 40)), ("beta", (40, 80, 200))):
            Image.new("RGB", (320, 180), rgb).save(self.images_dir / f"{name}.png")
        self.library = WallpaperLibrary(self.images_dir)
        self.native = FakeNativeSettings()
        self.adapter = FakeWallpaperAdapter()
        self.settings_path = self.tmp / "settings.json"
        self.settings = SettingsStore(self.settings_path)
        self.pages: list[WallpapersPage] = []

    def tearDown(self):
        for page in self.pages:
            page.shutdown()
            page.close()
            page.deleteLater()
        self.app.processEvents()

    def make_page(self, **kwargs) -> WallpapersPage:
        native = kwargs.pop("native_settings", self.native)
        library = kwargs.pop("wallpaper_library", self.library)
        adapter = kwargs.pop("wallpaper_adapter", self.adapter)
        settings = kwargs.pop("settings", self.settings)
        kwargs.setdefault("engine_probe", lambda: {"installed": True, "running": True, "error": ""})
        page = WallpapersPage(
            settings, self.theme_manager, native_settings=native,
            wallpaper_library=library, wallpaper_adapter=adapter, **kwargs,
        )
        self.pages.append(page)
        return page

    def test_legacy_desktop_controls_all_reachable_and_apply(self):
        page = self.make_page()
        labels = {b.text() for b in page.appearance_buttons.values()}
        expected = {
            text("wallpapers_dark_mode"), text("wallpapers_light_mode"),
            text("wallpapers_show_icons"), text("wallpapers_hide_icons"),
            text("wallpapers_show_taskbar"), text("wallpapers_hide_taskbar"),
        }
        self.assertEqual(labels, expected)
        page.appearance_buttons[("theme", True)].click()
        page.appearance_buttons[("theme", False)].click()
        page.appearance_buttons[("desktop_icons", True)].click()
        page.appearance_buttons[("desktop_icons", False)].click()
        page.appearance_buttons[("taskbar", True)].click()
        page.appearance_buttons[("taskbar", False)].click()
        self.assertEqual(self.native.applied, [
            ("theme", True), ("theme", False),
            ("desktop_icons", True), ("desktop_icons", False),
            ("taskbar", True), ("taskbar", False),
        ])

        for mode in ("internal", "clone", "extend", "external"):
            page.display_buttons[mode].click()
            self.assertEqual(self.native.applied[-1], ("display_mode", mode))

        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(self.images_dir / "alpha.png"), "Images")):
            page._on_choose_wallpaper = None
            page.choose_wallpaper()
        self.assertEqual(self.native.applied[-1], ("wallpaper", str(self.images_dir / "alpha.png")))

        with patch("PySide6.QtWidgets.QColorDialog.getColor", return_value=QColor(10, 20, 30)):
            page._on_choose_accent = None
            page.choose_accent()
        self.assertEqual(self.native.applied[-1], ("accent", {"red": 10, "green": 20, "blue": 30}))

        # Slideshow enable and interval preserved (30..3600 s).
        self.assertEqual(page.slideshow_interval.minimum(), 30)
        self.assertEqual(page.slideshow_interval.maximum(), 3600)
        page.slideshow_interval.setValue(120)
        self.assertEqual(self.settings.get("slideshow_interval_s"), 120)
        page.slideshow_enabled.setChecked(True)
        self.app.processEvents()
        self.assertTrue(page.slideshow_timer.isActive())
        self.assertEqual(self.settings.get("slideshow_enabled"), True)
        page.slideshow_enabled.setChecked(False)
        self.assertFalse(page.slideshow_timer.isActive())

        # Restore previous settings re-enables controls and reports status.
        for control in page.native_setting_controls:
            self.assertTrue(control.isEnabled())
        page.restore_previous()
        self.assertEqual(self.native.restore_calls, 1)
        self.assertEqual(page.status_label.text(), text("wallpapers_restore_ok"))

        # Shuffle is disabled with a visible plain reason.
        self.assertFalse(page.slideshow_shuffle.isEnabled())
        self.assertTrue(text("wallpapers_slideshow_shuffle_unsupported"))

    def test_recovery_error_disables_native_controls_until_restore(self):
        page = self.make_page(native_ready=False, initial_error="journal locked")
        self.assertIn("journal locked", page.status_label.text())
        for control in page.native_setting_controls:
            self.assertFalse(control.isEnabled())
        self.assertTrue(page.restore_button.isEnabled())
        page.restore_previous()
        for control in page.native_setting_controls:
            self.assertTrue(control.isEnabled())

    def test_thumb_grid_current_mark_selection_and_monitors(self):
        items = self.library.list()
        self.assertEqual(len(items), 2)
        self.settings.set("wallpaper_current_id", items[1].id)
        self.settings.save()
        page = self.make_page()
        self.assertEqual(page.thumb_grid.current_id, items[1].id)
        self.assertEqual(len(page.thumb_grid._cells), 2)
        page.thumb_grid.select(items[0].id)
        self.assertTrue(self.native.applied, "selecting a thumbnail applies its wallpaper")
        self.assertEqual(self.native.applied[-1][0], "wallpaper")
        self.assertEqual(self.settings.get("wallpaper_current_id"), items[0].id)
        self.assertEqual(page.thumb_grid.current_id, items[0].id)

        # Monitor picker reuses ScreenMap monitor drawing.
        self.assertTrue(page.screen_map.monitor_picker)
        self.assertTrue(page.screen_map.canvas.monitor_picker)
        self.assertEqual(len(page.screen_map.canvas._edge_buttons), 0)
        page.screen_map.monitorSelected.emit("MONITOR-2")
        self.assertEqual(self.settings.get("wallpaper_monitor"), "MONITOR-2")
        self.assertEqual(page.screen_map.canvas.selected_monitor, "MONITOR-2")
        page.all_monitors_button.click()
        self.assertEqual(self.settings.get("wallpaper_monitor"), "all")

        # Fit mode combo offers all modes and applies guarded fit values.
        modes = {page.fit_mode_combo.itemData(i) for i in range(page.fit_mode_combo.count())}
        self.assertEqual(modes, {"fill", "fit", "stretch", "tile", "center", "span"})
        page.fit_mode_combo.setCurrentIndex(page.fit_mode_combo.findData("fit"))
        self.assertIn(("wallpaper_fit", "fit"), self.native.applied)
        self.assertEqual(self.settings.get("wallpaper_fit"), "fit")

    def test_screen_map_default_keeps_island_edge_buttons(self):
        from padstudio.ui.island.placement import Placement, Rect, Screen
        widget = ScreenMap(self.theme_manager)
        self.addCleanup(widget.deleteLater)
        screen = Screen(
            "Primary", "s1", "m1", Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040),
            1.0, True,
        )
        widget.set_screens([screen])
        widget.set_placement(Placement("primary", "top", "center", 8, 0, "pill", "medium"))
        self.assertEqual(len(widget.canvas._edge_buttons), 4)

        page = self.make_page()
        page.refresh_monitors()
        canvas = page.screen_map.canvas
        rects = canvas._screen_rects()
        self.assertTrue(rects)
        clicked: list[str] = []
        page.screen_map.monitorSelected.connect(clicked.append)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=rects[0].center().toPoint())
        self.assertEqual(len(clicked), 1)
        self.assertIsInstance(clicked[0], str)

    def test_live_card_engine_states_pause_play_and_toggles(self):
        states = {"installed": True, "running": True}
        page = self.make_page(engine_probe=lambda: {**states, "error": ""})
        page.refresh_engine_status()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(page.engine_chip.status, "running")
        self.assertEqual(page.engine_chip.text(), text("status_running"))

        states.update({"running": False})
        page.refresh_engine_status()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(page.engine_chip.status, "installed")

        states.update({"installed": False})
        page.refresh_engine_status()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(page.engine_chip.status, "not_installed")

        main_thread = threading.get_ident()
        page.wallpaper_pause_button.click()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(self.adapter.calls[-1][0], "pause")
        self.assertNotEqual(self.adapter.calls[-1][1], main_thread, "pause runs off UI thread")
        self.assertEqual(self.settings.get("wallpaper_paused"), True)

        page.wallpaper_play_button.click()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(self.adapter.calls[-1][0], "play")
        self.assertEqual(self.settings.get("wallpaper_paused"), False)

        # Error from adapter surfaces in plain words naming the problem.
        self.adapter.ok = False
        page.control_wallpaper("pause")
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertIn("engine refused", page.status_label.text())

        page.fullscreen_pause_toggle.setChecked(True)
        self.assertEqual(self.settings.get("game_mode"), True)
        page.fullscreen_pause_toggle.setChecked(False)
        self.assertEqual(self.settings.get("game_mode"), False)
        self.assertFalse(page.battery_pause_toggle.isEnabled())

    def test_probe_dedupes_until_hidden_and_shutdown_stops_timer(self):
        calls = []
        states = {"installed": True, "running": True, "error": ""}

        def probe():
            calls.append(1)
            return dict(states)

        page = self.make_page(engine_probe=probe)
        page.on_show()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(len(calls), 1)
        page.on_show()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(len(calls), 1)
        page.on_hide()
        page.on_show()
        self.assertTrue(page.wait_for_idle(self.app))
        self.assertEqual(len(calls), 2)

        page.slideshow_interval.setValue(45)
        page.slideshow_enabled.setChecked(True)
        self.app.processEvents()
        self.assertTrue(page.slideshow_timer.isActive())
        self.assertEqual(page.slideshow_timer.interval(), 45000)
        page.shutdown()
        self.assertFalse(page.slideshow_timer.isActive())
        self.assertTrue(page.thumb_grid._stop)

    def test_studio_window_replaces_legacy_desktop_and_preserves_phone_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            patches = (
                patch.object(config, "SETTINGS_PATH", root / "settings.json"),
                patch.object(config, "NATIVE_SETTINGS_JOURNAL_PATH", root / "journal.json"),
                patch.object(config, "STUDIO_TOKEN_PATH", root / "studio.token"),
                patch.object(config, "ISLAND_NOTES_PATH", root / "island" / "notes.json"),
                patch.object(config, "ISLAND_SHELF_PATH", root / "island" / "shelf.json"),
                patch.object(config, "APPS_PATH", root / "apps.json"),
                patch.object(config, "WALLPAPERS_PATH", root / "wallpapers"),
                patch.object(IpcClient, "request", return_value={"ok": False}),
            )
            for item in patches:
                item.start()
            try:
                wallpapers_dir = root / "wallpapers"
                wallpapers_dir.mkdir(parents=True, exist_ok=True)
                from PIL import Image
                Image.new("RGB", (320, 180), (90, 140, 200)).save(
                    wallpapers_dir / "studio-one.png",
                )
                from padstudio.ui.studio import StudioWindow
                window = StudioWindow()
                self.addCleanup(window.deleteLater)
                self.assertIsInstance(window.shell.router.preload("wallpapers"), WallpapersPage)
                self.assertNotIsInstance(window.wallpapers_page, LegacyPage)
                self.assertIs(window.native_status, window.wallpapers_page.status_label)
                self.assertIs(window.native_setting_controls, window.wallpapers_page.native_setting_controls)
                self.assertIs(window.slideshow_timer, window.wallpapers_page.slideshow_timer)

                window.native_settings = FakeNativeSettings()
                window.wallpapers_page.native_settings_ready = False
                window._restore_native_settings()
                self.assertTrue(window.wallpapers_page.native_settings_ready)
                for setting, value, expected_key, expected_val in (
                    ("dark_mode", True, "theme", True),
                    ("desktop_icons", False, "desktop_icons", False),
                    ("taskbar_hide", True, "taskbar", False),
                ):
                    ok, _message = window._execute_phone_command({"a": "toggle", "id": setting, "v": value})
                    self.assertTrue(ok)
                    self.assertEqual(window.native_settings.applied[-1], (expected_key, expected_val))
                window.wallpaper_adapter = self.adapter
                ok, _message = window._execute_phone_command({"a": "toggle", "id": "wallpaper_pause", "v": True})
                self.assertTrue(ok)
                self.assertEqual(self.adapter.calls[-1][0], "pause")

                window._slideshow_next()
                current = window.settings.get("wallpaper_current_id")
                self.assertTrue(current)
                self.assertEqual(window.wallpapers_page.thumb_grid.current_id, current)
                self.assertEqual(window.native_settings.applied[-1][0], "wallpaper")
                window._set_slideshow_enabled(True)
                self.assertTrue(window.slideshow_timer.isActive())
                self.assertEqual(
                    window.slideshow_timer.interval(),
                    window.slideshow_interval.value() * 1000,
                )
                window.close()
                self.assertFalse(window.slideshow_timer.isActive())
            finally:
                for item in reversed(patches):
                    item.stop()


if __name__ == "__main__":
    unittest.main()
