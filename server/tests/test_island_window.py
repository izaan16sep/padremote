from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from padstudio.core.settings import SettingsStore
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.theme_manager import ThemeManager
from padstudio.ui.island.state import IslandState
from padstudio.ui.island.placement import Rect, Screen
from padstudio.ui.island.surface import IslandSurface
from padstudio.ui.island.window import IslandWindow
from padstudio.winapi import animations, fullscreen, windowstyle


class FakeWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.flags = None
        self.attributes = {}

    def setWindowFlags(self, flags) -> None:
        self.flags = flags

    def setAttribute(self, attribute, value=True) -> None:
        self.attributes[attribute] = value

    def winId(self) -> int:
        return 17


class FakeUser32:
    def __init__(self, style: int) -> None:
        self.style = style
        self.set_calls = []

    def GetWindowLongPtrW(self, hwnd: int, index: int) -> int:
        self.assert_call(hwnd, index)
        return self.style

    def SetWindowLongPtrW(self, hwnd: int, index: int, style: int) -> int:
        self.assert_call(hwnd, index)
        self.set_calls.append(style)
        self.style = style
        return 1

    @staticmethod
    def assert_call(hwnd: int, index: int) -> None:
        if hwnd != 17 or index != -20:
            raise AssertionError("Unexpected window style request.")


class FakeShell32:
    def __init__(self, state: int, result: int = 0) -> None:
        self.state = state
        self.result = result

    def SHQueryUserNotificationState(self, state_pointer) -> int:
        import ctypes

        ctypes.cast(state_pointer, ctypes.POINTER(ctypes.c_int))[0] = self.state
        return self.result


class FakeAnimationApi:
    def __init__(self, enabled: int, succeeded: int = 1) -> None:
        self.enabled = enabled
        self.succeeded = succeeded
        self.actions = []

    def SystemParametersInfoW(
        self, action: int, parameter: int, value_pointer, flags: int,
    ) -> int:
        import ctypes

        self.actions.append((action, parameter, flags))
        ctypes.cast(value_pointer, ctypes.POINTER(ctypes.c_int))[0] = self.enabled
        return self.succeeded


class IslandWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.builtin = Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks"

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.manager = ThemeManager(
            LookLibrary(self.builtin, Path(self.temporary.name) / "looks")
        )
        self.manager.apply("midnight")

    def test_island_flags_apply_through_fake_windows_api(self):
        fake = FakeUser32(0x00040000)
        window = FakeWindow()
        with patch.object(windowstyle.sys, "platform", "win32"):
            self.assertTrue(windowstyle.apply_island_window_style(window, fake))
        expected = 0x00000080 | 0x08000000
        self.assertEqual(fake.style, expected)
        self.assertEqual(fake.set_calls, [expected])
        self.assertTrue(
            window.flags & Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.assertTrue(window.flags & Qt.WindowType.Tool)
        self.assertTrue(window.flags & Qt.WindowType.WindowStaysOnTopHint)
        self.assertTrue(
            window.attributes[Qt.WidgetAttribute.WA_ShowWithoutActivating]
        )

    def test_island_style_is_a_safe_noop_off_windows(self):
        fake = FakeUser32(0)
        with patch.object(windowstyle.sys, "platform", "linux"):
            self.assertFalse(windowstyle.apply_island_window_style(FakeWindow(), fake))
        self.assertEqual(fake.set_calls, [])

    def test_fullscreen_wrapper_uses_fake_shell_api(self):
        with patch.object(fullscreen.sys, "platform", "win32"):
            self.assertTrue(fullscreen.is_fullscreen(FakeShell32(3)))
            self.assertFalse(fullscreen.is_fullscreen(FakeShell32(5)))
            self.assertFalse(fullscreen.is_fullscreen(FakeShell32(3, result=1)))
        with patch.object(fullscreen.sys, "platform", "linux"):
            self.assertFalse(fullscreen.is_fullscreen(FakeShell32(3)))

    def test_system_animation_setting_uses_fake_user_api(self):
        enabled = FakeAnimationApi(1)
        disabled = FakeAnimationApi(0)
        with patch.object(animations.sys, "platform", "win32"):
            self.assertTrue(animations.show_animations_enabled(enabled))
            self.assertFalse(animations.show_animations_enabled(disabled))
        self.assertEqual(enabled.actions, [(0x1042, 0, 0)])
        with patch.object(animations.sys, "platform", "linux"):
            self.assertTrue(
                animations.show_animations_enabled(FakeAnimationApi(0))
            )

    def test_surface_paints_opaque_rounded_shape_and_glass_opacity(self):
        surface = IslandSurface(self.manager)
        surface.resize(232, 36)
        image = QImage(surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        surface.render(painter, QPoint())
        painter.end()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(116, 18).alpha(), 255)

        theme = self.manager.theme
        self.manager.theme = type(theme)(
            **{**theme.__dict__, "material": "glass", "glass_opacity": 0.5}
        )
        surface.update()
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        surface.render(painter, QPoint())
        painter.end()
        self.assertGreaterEqual(
            image.pixelColor(116, 18).alpha(),
            round(255 * 0.72) - 1,
        )
        backdrop = QImage(
            surface.size(), QImage.Format.Format_ARGB32_Premultiplied,
        )
        backdrop.fill(QColor(13, 40, 90))
        surface.set_backdrop(backdrop, "backdrop")
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        surface.render(painter, QPoint())
        painter.end()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(116, 18), QColor(13, 40, 90))
        surface.close()

    def test_blur_capture_exclusion_tracks_visibility_and_close(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        settings.set("island_blur", "auto")
        self.manager.theme = replace(self.manager.theme, material="acrylic")
        calls = []
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
            capture_exclusion_setter=lambda _hwnd, enabled: (
                calls.append(enabled) or True
            ),
        )
        with (
            patch(
                "padstudio.ui.island.window.capture_exclusion_supported",
                return_value=True,
            ),
            patch.object(window, "_request_backdrop_capture"),
        ):
            window.show()
            self.app.processEvents()
            window._apply_capture_exclusion()
            self.assertEqual(calls, [True])
            window.hide()
            self.app.processEvents()
            self.assertEqual(calls, [True, False])

            window.show()
            self.app.processEvents()
            window._apply_capture_exclusion()
            self.assertEqual(calls, [True, False, True])
            window.close()
            self.assertEqual(calls, [True, False, True, False])

    def test_window_size_matches_initial_state_and_surface(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        self.assertEqual(window.size(), window.surface.size())
        self.assertEqual(window.size().width(), 232)
        self.assertEqual(window.size().height(), 36)
        self.assertEqual(
            window.machine.modules,
            ("phone", "now", "system"),
        )
        self.assertEqual(
            set(window.view.modules),
            {
                "phone", "now", "system", "home", "controls",
                "apps", "settings", "timers", "clipboard", "shelf",
                "scenes",
            },
        )
        window.close()

    def test_safe_mode_uses_run_only_defaults_without_rewriting_settings(self):
        path = Path(self.temporary.name) / "settings.json"
        settings = SettingsStore(path)
        settings.set("island_enabled", False)
        settings.set("island_edge", "bottom")
        settings.set(
            "island_monitor",
            {"name": "gone", "serial": "gone", "model": "gone"},
        )
        settings.set("island_locked", False)
        settings.set("island_shape", "rounded")
        settings.set("look_material", "acrylic")
        settings.save()
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
            safe_mode=True,
        )
        self.assertTrue(settings.get("island_enabled"))
        self.assertEqual(settings.get("island_edge"), "top")
        self.assertEqual(settings.get("island_monitor"), "primary")
        self.assertTrue(settings.get("island_locked"))
        self.assertEqual(settings.get("island_shape"), "auto")
        self.assertIsNone(settings.get("look_material"))
        disk = SettingsStore(path)
        self.assertFalse(disk.get("island_enabled"))
        self.assertEqual(disk.get("island_edge"), "bottom")
        self.assertFalse(disk.get("island_locked"))
        self.assertEqual(disk.get("island_shape"), "rounded")
        self.assertEqual(disk.get("look_material"), "acrylic")
        window.close()

    def test_locked_island_ignores_drag_events(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        self.assertNotIn(
            window.phone_module.pair_button, window._drag_targets,
        )
        self.assertFalse(window.eventFilter(
            window.view, QEvent(QEvent.Type.MouseButtonPress),
        ))
        self.assertIsNone(window._drag_origin)
        window.close()

    def test_unlocked_drag_snaps_and_persists_placement_atomically(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        settings.set("island_locked", False)
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        start = QPoint(window.x() + 40, window.y() + 18)

        def event(event_type, point, button=Qt.MouseButton.LeftButton, buttons=Qt.MouseButton.LeftButton):
            return SimpleNamespace(
                type=lambda: event_type,
                globalPosition=lambda: SimpleNamespace(toPoint=lambda: point),
                button=lambda: button,
                buttons=lambda: buttons,
            )

        window.eventFilter(
            window.view,
            event(QEvent.Type.MouseButtonPress, start),
        )
        self.assertTrue(window.eventFilter(
            window.view,
            event(QEvent.Type.MouseMove, start + QPoint(80, 60)),
        ))
        self.assertTrue(window.eventFilter(
            window.view,
            event(
                QEvent.Type.MouseButtonRelease,
                start + QPoint(80, 60),
                buttons=Qt.MouseButton.NoButton,
            ),
        ))
        self.assertIsInstance(settings.get("island_monitor"), dict)
        self.assertIn(
            settings.get("island_edge"),
            {"top", "right", "bottom", "left"},
        )
        self.assertGreaterEqual(settings.get("island_offset_dp"), 0)
        self.assertLessEqual(settings.get("island_offset_dp"), 48)
        self.assertEqual(
            SettingsStore(settings.path).get("island_offset_along_dp"),
            settings.get("island_offset_along_dp"),
        )
        window.close()

    def test_offscreen_placement_recovers_for_run_without_saving(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        settings.set("island_edge", "top")
        settings.set("island_align", "start")
        settings.set("island_offset_along_dp", -800)
        settings.set("island_modules", ["now"])
        settings.save()
        screen = Screen(
            "DISPLAY1", "serial", "model",
            Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040),
            primary=True,
        )
        with (
            patch(
                "padstudio.ui.island.window.screen_descriptors",
                return_value=[screen],
            ),
            patch(
                "padstudio.ui.island.controller.screen_descriptors",
                return_value=[screen],
            ),
        ):
            window = IslandWindow(
                theme_manager=self.manager,
                settings=settings,
                style_applier=lambda _window: False,
            )
            window.show()
            self.app.processEvents()
            self.assertEqual(window._runtime_placement.align, "center")
            self.assertEqual(window._runtime_placement.edge, "top")
            self.assertEqual(window.machine.peek_module, "now")
            self.assertEqual(window.settings.get("island_offset_along_dp"), -800)
            self.assertEqual(
                window.view.glance_label.text(),
                "Island moved back to the default spot",
            )
            self.assertEqual(window.machine.state, IslandState.PEEK)
            window.close()

    def test_controller_animates_rectangle_and_radius_together(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        settings.set("ui_reduce_motion", "off")
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        window.show()
        self.app.processEvents()
        window.controller.click()
        self.assertEqual(window.machine.state, IslandState.EXPANDED)
        self.assertEqual(window.controller.animation.duration(), 250)
        self.assertEqual(
            window.controller.animation.easingCurve().type(),
            window.controller.animation.easingCurve().Type.OutCubic,
        )
        window.controller.animation.setCurrentTime(125)
        self.assertGreater(window.height(), 36)
        self.assertNotEqual(window.surface.corner_radius, 18)
        window.controller.click()
        self.assertEqual(
            window.controller.animation.easingCurve().type(),
            window.controller.animation.easingCurve().Type.InCubic,
        )
        window.controller.animation.stop()
        window.close()

    def test_reduce_motion_setting_and_system_preference(self):
        settings = SettingsStore(Path(self.temporary.name) / "settings.json")
        settings.set("ui_reduce_motion", "on")
        window = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        window.show()
        self.app.processEvents()
        window.controller.click()
        self.assertTrue(window.controller.reduced_motion)
        self.assertEqual(window.width(), 440)
        self.assertEqual(window.height(), 208)
        window.close()

        settings.set("ui_reduce_motion", "system")
        system_reduced = IslandWindow(
            theme_manager=self.manager,
            settings=settings,
            style_applier=lambda _window: False,
        )
        system_reduced.controller.set_reduced_motion(
            "system", system_animations_enabled=False,
        )
        self.assertTrue(system_reduced.controller.reduced_motion)
        system_reduced.controller.set_reduced_motion(
            "system", system_animations_enabled=True,
        )
        self.assertFalse(system_reduced.controller.reduced_motion)
        system_reduced.close()


if __name__ == "__main__":
    unittest.main()
