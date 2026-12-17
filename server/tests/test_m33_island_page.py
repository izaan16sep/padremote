import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from padstudio.core.settings import SettingsStore
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.island.state import IslandState
from padstudio.ui.kit.segmented import SegmentedControl
from padstudio.ui.kit.slider import Slider
from padstudio.ui.kit.settings_row import SettingsRow
from padstudio.ui.kit.toggle import Toggle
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
        page.hover.setValue(1000)
        page.reduce_motion.buttons[1].click()
        page.hide_fullscreen_row.toggle.setChecked(False)
        self.settings.load()
        self.assertFalse(self.settings.get("island_enabled"))
        self.assertFalse(self.settings.get("island_hide_fullscreen"))
        self.assertEqual(
            self.settings.get("island_horizontal_offset_dp"), 125,
        )
        self.assertEqual(self.settings.get("island_scale"), 150)
        self.assertEqual(self.settings.get("island_idle_style"), "minimal")
        self.settings.load()
        self.assertEqual(self.settings.get("island_open_on"), "hover")
        self.assertEqual(self.settings.get("island_hover_delay_ms"), 1000)
        self.assertEqual(self.settings.get("ui_reduce_motion"), "on")
        page.close()

    def test_module_order_and_last_enabled_guard(self):
        page = IslandPage(self.settings, self.theme)
        mime_data = QMimeData()
        mime_data.setText("phone")
        drop = QDropEvent(
            QPointF(0, 0),
            Qt.DropAction.MoveAction,
            mime_data,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        page.module_cards["system"].dropEvent(drop)
        self.assertEqual(page._order, ["now", "system", "phone"])

        page.resize(1000, 1400)
        page.show()
        page.activateWindow()
        page.module_cards["phone"].toggle.setFocus()
        self.app.processEvents()
        QTest.keyClick(
            page.module_cards["phone"].toggle,
            Qt.Key.Key_Up,
            Qt.KeyboardModifier.AltModifier,
        )
        self.settings.load()
        self.assertEqual(
            self.settings.get("island_modules"),
            ["now", "phone", "system"],
        )
        page._order = ["phone"]
        self.settings.set("island_modules", ["phone"])
        self.settings.save()
        page._module_toggled("phone", False)
        phone_toggle = page._module_controls["phone"][0]
        self.assertTrue(phone_toggle.isChecked())
        self.assertEqual(self.settings.get("island_modules"), ["phone"])
        self.assertEqual(
            phone_toggle.toolTip(), "Keep at least one module on",
        )
        page.close()

    def test_hover_delay_visibility_and_saved_value(self):
        page = IslandPage(self.settings, self.theme)
        self.assertTrue(page.hover_row.isHidden())
        self.assertEqual(page.hover.minimum(), 0)
        self.assertEqual(page.hover.maximum(), 1000)

        page.open_on.buttons[1].click()
        self.assertFalse(page.hover_row.isHidden())
        page.hover.setValue(450)
        page.open_on.buttons[0].click()
        self.assertTrue(page.hover_row.isHidden())
        self.settings.load()
        self.assertEqual(self.settings.get("island_open_on"), "click")
        self.assertEqual(self.settings.get("island_hover_delay_ms"), 450)
        page.close()

    def test_preview_tracks_settings_tabs_and_crossfade_duration(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1200)
        page.show()
        self.app.processEvents()
        initial_size = page.preview_stage.island_surface.size()
        page.scale.setValue(125)
        self.assertEqual(
            page.preview_stage.last_synced_settings["island_scale"], 125,
        )
        self.assertNotEqual(
            page.preview_stage.island_surface.size(), initial_size,
        )
        page.idle.buttons[1].click()
        self.assertIs(page.preview_stage.island_view._state, IslandState.MINIMAL)

        page.preview_stage.set_mode("open")
        page.preview_stage.island_view.tab_buttons["system"].click()
        self.assertIs(
            page.preview_stage.island_view._state, IslandState.EXPANDED,
        )
        self.assertEqual(page.preview_stage.active_module, "system")

        self.settings.set("island_style", "legacy")
        page._select_float()
        self.settings.load()
        self.assertEqual(self.settings.get("island_style"), "float")
        self.assertEqual(page.preview_stage._fade_animation.duration(), 150)
        self.assertTrue(page.toast.undo_button.isVisible())
        page.toast.undo_button.click()
        self.assertEqual(self.settings.get("island_style"), "legacy")
        self.assertFalse(page.float_tile.isChecked())
        page.close()

    def test_shared_control_dimensions_and_narrow_row_wrap(self):
        page = IslandPage(self.settings, self.theme)
        self.assertEqual(page.scale.width(), 260)
        self.assertEqual(page.idle.buttons[0].height(), 30)
        toggle = Toggle()
        self.assertEqual((toggle.sizeHint().width(), toggle.sizeHint().height()), (44, 24))

        container = QWidget()
        container_layout = QVBoxLayout(container)
        row = SettingsRow(
            "A setting with a longer label",
            "A long description wraps beneath the title at narrower window sizes.",
            container,
        )
        controls = QWidget(row)
        controls_layout = QHBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.addWidget(Slider(controls))
        controls_layout.addWidget(QLabel("100%", controls))
        row.layout().addWidget(controls)
        container_layout.addWidget(row)
        container.resize(420, 220)
        container.show()
        self.app.processEvents()
        self.assertEqual(
            row._layout.direction(),
            row._layout.Direction.TopToBottom,
        )
        self.assertLessEqual(row.minimumSizeHint().width(), 420)
        self.assertGreater(row.heightForWidth(row.width()), 56)
        self.assertTrue(row.rect().contains(controls.geometry()))
        self.assertFalse(row.text_content.geometry().intersects(controls.geometry()))
        container.close()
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
