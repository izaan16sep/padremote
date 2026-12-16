import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from padstudio.core.settings import SettingsStore
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.theme_manager import ThemeManager
from padstudio.ui.pages.island import IslandPage


class IslandPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.settings = SettingsStore(
            Path(self.temporary.name) / "settings.json"
        )
        library = LookLibrary(
            Path(__file__).resolve().parents[1]
            / "padstudio"
            / "data"
            / "looks",
            Path(self.temporary.name) / "looks",
        )
        self.theme = ThemeManager(library)
        self.theme.apply("midnight")

    def test_island_settings_write_at_once(self):
        page = IslandPage(self.settings, self.theme)
        page.visible_toggle.setChecked(False)
        page.horizontal.setValue(125)
        page.scale.setValue(150)
        page.idle.buttons[1].click()
        page.open_on.buttons[1].click()
        page.hover.setValue(300)
        page.reduce_motion.buttons[1].click()
        self.settings.load()
        self.assertFalse(self.settings.get("island_enabled"))
        self.assertEqual(
            self.settings.get("island_horizontal_offset_dp"), 125,
        )
        self.assertEqual(self.settings.get("island_scale"), 150)
        self.assertEqual(self.settings.get("island_idle_style"), "minimal")
        self.settings.load()
        self.assertEqual(self.settings.get("island_open_on"), "hover")
        self.assertEqual(self.settings.get("island_hover_delay_ms"), 300)
        self.assertEqual(self.settings.get("ui_reduce_motion"), "on")
        page.close()

    def test_module_order_and_last_enabled_guard(self):
        page = IslandPage(self.settings, self.theme)
        page._move_module("phone", 1)
        self.settings.load()
        self.assertEqual(
            self.settings.get("island_modules"),
            ["now", "phone", "system"],
        )
        page._order = ["phone"]
        page._module_toggled("phone", False)
        phone_toggle = page._module_controls["phone"][0]
        self.assertTrue(phone_toggle.isChecked())
        page.close()

    def test_migrates_invalid_horizontal_offset(self):
        path = Path(self.temporary.name) / "settings.json"
        path.write_text(
            '{"island_horizontal_offset_dp": 999}',
            encoding="utf-8",
        )
        store = SettingsStore(path)
        self.assertEqual(
            store.get("island_horizontal_offset_dp"),
            400,
        )


if __name__ == "__main__":
    unittest.main()
