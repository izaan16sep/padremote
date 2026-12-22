from __future__ import annotations

import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace

from PySide6.QtGui import QColor, QImage

from padstudio.core.theme.library import LookLibrary
from padstudio.review.swatches import make_backdrops
from padstudio.ui.island.backdrop import (
    BackdropProvider, blur_tint, minimum_contrast, should_capture_backdrop,
    surface_mode,
)
from padstudio.winapi.capture import capture_exclusion_supported
from padstudio.winapi.prefs import transparency_effects_enabled


class BackdropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.looks = Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks"
        cls.temporary = tempfile.TemporaryDirectory()
        cls.library = LookLibrary(cls.looks, Path(cls.temporary.name))

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_blur_tint_is_deterministic_and_smart_glass_is_readable(self):
        backdrops = make_backdrops(48, 28)
        self.assertEqual(len(backdrops), 7)
        for look_id in ("frost", "amber-glass"):
            theme = self.library.resolve(look_id)
            for name, pixels in backdrops:
                first = blur_tint(pixels, theme.material, theme)
                second = blur_tint(pixels, theme.material, theme)
                self.assertEqual(first.tobytes(), second.tobytes(), name)
                self.assertGreaterEqual(
                    minimum_contrast(first, theme.colors["on_island"]),
                    4.5,
                    (look_id, name),
                )

    def test_surface_mode_uses_glass_fallbacks(self):
        self.assertEqual(
            surface_mode("acrylic", "auto", True, True), "backdrop",
        )
        self.assertEqual(
            surface_mode("acrylic", "auto", False, True), "glass",
        )
        self.assertEqual(
            surface_mode("glass", "off", True, True), "glass",
        )
        self.assertEqual(
            surface_mode("acrylic", "auto", True, False), "solid",
        )
        self.assertEqual(
            surface_mode("solid", "auto", True, True), "solid",
        )

    def test_capture_is_never_requested_when_ineligible(self):
        for material, blur, visible, pad_active, fullscreen in (
            ("acrylic", "off", True, False, False),
            ("acrylic", "auto", False, False, False),
            ("glass", "auto", True, True, False),
            ("glass", "auto", True, False, True),
        ):
            self.assertFalse(should_capture_backdrop(
                material, blur, visible, pad_active, fullscreen,
            ))
        self.assertTrue(should_capture_backdrop(
            "acrylic", "auto", True, False, False,
        ))

    def test_provider_build_and_capture_fallbacks(self):
        image = QImage(20, 10, QImage.Format.Format_RGB888)
        image.fill(QColor(13, 40, 90))

        class FakePixmap:
            def isNull(self):
                return False

            def toImage(self):
                return image

        class FakeScreen:
            def __init__(self):
                self.calls = []

            def geometry(self):
                return SimpleNamespace(x=lambda: 0, y=lambda: 0)

            def grabWindow(self, *args):
                self.calls.append(args)
                return FakePixmap()

        screen = FakeScreen()
        rect = SimpleNamespace(
            x=lambda: 5, y=lambda: 7, width=lambda: 20, height=lambda: 10,
        )
        old = BackdropProvider(build_reader=lambda: 17763)
        self.assertIsNone(old.capture(screen, rect))
        self.assertEqual(screen.calls, [])
        current = BackdropProvider(build_reader=lambda: 19041)
        captured = current.capture(screen, rect)
        self.assertEqual(screen.calls, [(0, 5, 7, 20, 10)])
        self.assertEqual(captured.size, (20, 10))
        self.assertEqual(captured.getpixel((4, 4)), (13, 40, 90))
        self.assertFalse(capture_exclusion_supported(17763))
        self.assertTrue(capture_exclusion_supported(19041))
        self.assertTrue(capture_exclusion_supported(22621))
        self.assertFalse(capture_exclusion_supported(True))

    def test_transparency_preference_falls_back_to_assume_on(self):
        class FakeKey:
            def __init__(self, value):
                self.value = value

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        class FakeRegistry:
            HKEY_CURRENT_USER = object()

            def __init__(self, value):
                self.value = value

            def OpenKey(self, *_args):
                if self.value is None:
                    raise OSError("missing")
                return FakeKey(self.value)

            def QueryValueEx(self, key, _name):
                return key.value, 0

        self.assertFalse(transparency_effects_enabled(
            FakeRegistry(0), platform="win32",
        ))
        self.assertTrue(transparency_effects_enabled(
            FakeRegistry(1), platform="win32",
        ))
        self.assertTrue(transparency_effects_enabled(
            FakeRegistry(None), platform="win32",
        ))
        self.assertTrue(transparency_effects_enabled(platform="linux"))


if __name__ == "__main__":
    unittest.main()
