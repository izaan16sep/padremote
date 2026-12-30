import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from padstudio.core.settings import SettingsStore, migrate_settings
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.island.state import IslandState
from padstudio.ui.kit.icon import Icon
from padstudio.ui.kit.icon_chip import IconChip
from padstudio.ui.pages.island import IslandPage
from padstudio.ui.theme_manager import ThemeManager
from padstudio.ui.island.modules import NowModule, PhoneModule, SystemModule
from padstudio.ui.island.view import IslandView


_ICON_NAMES = (
    "music", "house", "sliders-horizontal", "smartphone", "cpu",
    "clipboard", "folder-down", "timer", "clapperboard", "app-window",
    "settings", "play", "pause", "skip-back", "skip-forward", "volume-2",
    "sun", "mic", "camera", "wifi", "battery-medium", "layout-grid",
)


class IconTabsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.server_root = Path(__file__).resolve().parents[1]

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.settings = SettingsStore(
            Path(self.temporary.name) / "settings.json",
        )
        self.theme = ThemeManager(LookLibrary(
            self.server_root / "padstudio" / "data" / "looks",
            Path(self.temporary.name) / "looks",
        ))
        self.theme.apply("midnight")

    def test_requested_icons_and_license_are_present(self):
        icon_root = self.server_root / "padstudio" / "data" / "icons"
        for name in _ICON_NAMES:
            with self.subTest(name=name):
                self.assertTrue((icon_root / f"{name}.svg").is_file())
        self.assertTrue((icon_root / "LICENSE-lucide.txt").is_file())

    def test_svg_color_is_rendered_and_dpr_is_cached(self):
        color = "#d94a3f"
        standard = Icon._load("music", 16, color, 1.0)
        high_dpi = Icon._load("music", 16, color, 2.0)
        self.assertIs(Icon._load("music", 16, color, 1.0), standard)
        self.assertIsNot(
            Icon._load("music", 16, "#4a77d9", 1.0), standard,
        )
        self.assertIsNotNone(standard)
        self.assertIsNotNone(high_dpi)
        self.assertEqual((standard.width(), standard.height()), (16, 16))
        self.assertEqual((high_dpi.width(), high_dpi.height()), (32, 32))
        self.assertEqual(high_dpi.devicePixelRatio(), 2.0)
        image = standard.toImage()
        pixels = [
            image.pixelColor(x, y)
            for y in range(image.height())
            for x in range(image.width())
            if image.pixelColor(x, y).alpha() > 200
        ]
        self.assertTrue(pixels)
        expected = QColor(color)
        strongest = max(pixels, key=lambda pixel: pixel.alpha())
        self.assertEqual(
            (strongest.red(), strongest.green(), strongest.blue()),
            (expected.red(), expected.green(), expected.blue()),
        )

    def test_icon_refreshes_theme_role_on_theme_change(self):
        icon = Icon("music", 16, "accent", theme_manager=self.theme)
        before = icon.pixmap()
        before_color = self.theme.theme.colors["accent"]
        self.theme.apply("paper")
        after = icon.pixmap()
        after_color = self.theme.theme.colors["accent"]
        self.assertNotEqual(before_color, after_color)
        self.assertTrue(self._has_color(before, before_color))
        self.assertTrue(self._has_color(after, after_color))

    def test_icon_chip_states_expose_label_and_theme_colors(self):
        chip = IconChip("music", "Now", self.theme, "Open Now",)
        self.assertEqual(chip.size().width(), 32)
        self.assertEqual(chip.size().height(), 32)
        self.assertEqual(chip.toolTip(), "Now")
        self.assertEqual(chip.accessibleName(), "Now")
        self.assertEqual(chip.accessibleDescription(), "Open Now")
        self.assertEqual(chip.text(), "")
        self.assertFalse(chip.icon().isNull())

        chip.setChecked(True)
        self.assertEqual(chip.text(), "Now")
        self.assertGreater(chip.width(), 32)
        self.assertEqual(chip.accessibleName(), "Now")
        chip.set_icons_enabled(False)
        self.assertEqual(chip.text(), "Now")
        self.assertTrue(chip.icon().isNull())
        chip.set_icons_enabled(True)
        self.assertEqual(chip.text(), "Now")

        chip.setChecked(False)
        self.assertEqual(chip.text(), "")
        self.assertEqual(chip.accessibleName(), "Now")
        self.assertEqual(chip.accessibleDescription(), "Open Now")
        self.assertEqual(chip.toolTip(), "Now")
        normal = chip.icon().pixmap(
            QSize(16, 16), QIcon.Mode.Normal, QIcon.State.Off,
        )
        active = chip.icon().pixmap(
            QSize(16, 16), QIcon.Mode.Normal, QIcon.State.On,
        )
        self.assertTrue(self._has_color(normal, self.theme.theme.colors["muted"]))
        self.assertTrue(self._has_color(active, self.theme.theme.colors["on_accent"]))

    def test_icon_chips_restore_tab_focus_after_theme_update(self):
        view = IslandView(
            self.theme, PhoneModule(), NowModule(), SystemModule(),
        )
        for button in view.tab_buttons.values():
            button.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.theme.apply("paper")
        self.app.processEvents()

        self.assertTrue(all(
            button.focusPolicy() & Qt.FocusPolicy.TabFocus
            for button in view.tab_buttons.values()
        ))

    def test_tab_focus_policy_and_accessible_names_survive_focus_changes(self):
        view = IslandView(
            self.theme, PhoneModule(), NowModule(), SystemModule(),
        )
        view.resize(440, 208)
        view.set_state(
            IslandState.EXPANDED,
            active_module="phone",
            peek_module=None,
            enabled_modules=("phone", "now", "system"),
        )
        view.show()
        self.app.processEvents()
        buttons = tuple(view.tab_buttons.values())
        for button in buttons:
            button.setFocus(Qt.FocusReason.TabFocusReason)
            self.app.processEvents()
            self.assertTrue(all(
                candidate.focusPolicy() & Qt.FocusPolicy.TabFocus
                for candidate in buttons
            ))

        for button in buttons:
            button.setAccessibleName(button.text())
        view.set_state(
            IslandState.EXPANDED,
            active_module="now",
            peek_module=None,
            enabled_modules=("phone", "now", "system"),
        )
        self.app.processEvents()
        self.assertTrue(all(
            button.accessibleName() == button.label
            for button in buttons
        ))
        self.assertTrue(view.tab_buttons["now"].isChecked())
        self.assertFalse(view.tab_buttons["phone"].isChecked())
        view.tab_buttons["system"].click()
        self.app.processEvents()
        self.assertTrue(view.tab_buttons["system"].isChecked())
        self.assertFalse(view.tab_buttons["now"].isChecked())
        view.close()

    def test_tab_row_wraps_at_small_width(self):
        view = IslandView(
            self.theme, PhoneModule(), NowModule(), SystemModule(),
        )
        view.resize(400, 200)
        view.set_state(
            IslandState.EXPANDED,
            active_module="now",
            peek_module=None,
            enabled_modules=("phone", "now", "system"),
        )
        view.show()
        self.app.processEvents()
        rows = {
            button.mapTo(view, button.rect().topLeft()).y()
            for button in view.tab_buttons.values()
            if button.isVisible()
        }
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(
            button.width() >= 32 and button.height() >= 32
            for button in view.tab_buttons.values()
        ))
        phone = view.tab_buttons["phone"]
        phone.setFocus()
        QTest.keyClick(phone, Qt.Key.Key_Right)
        self.assertTrue(view.tab_buttons["now"].isChecked())
        view.close()

    def test_island_labels_setting_restores_written_tabs(self):
        page = IslandPage(self.settings, self.theme)
        page.preview_stage.set_mode("open")
        self.assertEqual(self.settings.get("island_tab_icons"), "icons")
        self.assertEqual(
            {
                module: button.label
                for module, button in
                page.preview_stage.island_view.tab_buttons.items()
            },
            {
                "phone": "Phone",
                "now": "Now",
                "system": "System",
                "home": "Home",
                "controls": "Controls",
                "apps": "Apps",
                "settings": "Settings",
                "timers": "Timers",
                "clipboard": "Clipboard",
                "shelf": "Shelf",
                "scenes": "Scenes",
            },
        )

        page.tab_style.buttons[1].click()
        self.assertEqual(self.settings.get("island_tab_icons"), "labels")
        for button in page.preview_stage.island_view.tab_buttons.values():
            self.assertEqual(button.text(), button.label)
            self.assertTrue(button.icon().isNull())

        page.tab_style.buttons[0].click()
        self.assertEqual(self.settings.get("island_tab_icons"), "icons")
        self.assertEqual(
            page.preview_stage.island_view.tab_buttons["phone"].text(), "",
        )
        self.assertFalse(
            page.preview_stage.island_view.tab_buttons["phone"].icon().isNull()
        )
        page.close()

    def test_invalid_tab_icon_setting_migrates_to_enabled(self):
        self.assertEqual(
            migrate_settings({"island_tab_icons": True})["island_tab_icons"],
            "icons",
        )

    @staticmethod
    def _has_color(pixmap, color: str) -> bool:
        image = pixmap.toImage()
        expected = QColor(color)
        for y in range(image.height()):
            for x in range(image.width()):
                pixel = image.pixelColor(x, y)
                if pixel.alpha() > 0 and (
                    pixel.red(), pixel.green(), pixel.blue()
                ) == (
                    expected.red(), expected.green(), expected.blue()
                ):
                    return True
        return False


if __name__ == "__main__":
    unittest.main()
