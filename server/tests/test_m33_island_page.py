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
from padstudio.ui.island.geometry import island_size
from padstudio.ui.island.state import IslandState
from padstudio.ui.island.styles import STYLE_IDS, style_for
from padstudio.ui.kit.segmented import SegmentedControl
from padstudio.ui.kit.slider import Slider
from padstudio.ui.kit.settings_row import SettingsRow
from padstudio.ui.kit.toggle import Toggle
from padstudio.ui.theme_manager import ThemeManager
from padstudio.ui.pages.island import IslandPage
from padstudio.ui.strings import text
from padstudio.ui.metrics import ISLAND_STAGE_MIN_HEIGHT, ISLAND_STAGE_PADDING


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
        page.shift.setValue(125)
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
            self.settings.get("island_offset_along_dp"), 125,
        )
        self.assertEqual(self.settings.get("island_scale"), 150)
        self.assertEqual(self.settings.get("island_idle_style"), "minimal")
        self.settings.load()
        self.assertEqual(self.settings.get("island_open_on"), "hover")
        self.assertEqual(self.settings.get("island_hover_delay_ms"), 1000)
        self.assertEqual(self.settings.get("ui_reduce_motion"), "on")
        page.close()

    def test_placement_controls_save_and_reset_only_position_values(self):
        page = IslandPage(self.settings, self.theme)
        page.align.buttons[0].click()
        page.distance.setValue(24)
        page.shift.setValue(-120)
        page.lock_row.toggle.setChecked(False)
        page.shape.buttons[3].click()
        page.expanded_size.buttons[2].click()
        self.assertEqual(self.settings.get("island_align"), "start")
        self.assertEqual(self.settings.get("island_offset_dp"), 24)
        self.assertEqual(self.settings.get("island_offset_along_dp"), -120)
        self.assertFalse(self.settings.get("island_locked"))
        self.assertEqual(self.settings.get("island_shape"), "notch")
        self.assertEqual(self.settings.get("island_size_preset"), "large")
        page.screen_map.canvas._edge_buttons[(0, "bottom")].click()
        self.assertEqual(self.settings.get("island_edge"), "bottom")
        self.assertIsInstance(self.settings.get("island_monitor"), dict)
        self.settings.set("look_id", "aurora")
        self.settings.save()
        page.reset_position.click()
        self.assertEqual(self.settings.get("island_edge"), "top")
        self.assertEqual(self.settings.get("island_align"), "center")
        self.assertEqual(self.settings.get("island_offset_dp"), 8)
        self.assertEqual(self.settings.get("island_offset_along_dp"), 0)
        self.assertEqual(self.settings.get("island_monitor"), "primary")
        self.assertEqual(self.settings.get("look_id"), "aurora")
        self.assertFalse(self.settings.get("island_locked"))
        self.assertEqual(self.settings.get("island_shape"), "notch")
        self.assertEqual(self.settings.get("island_size_preset"), "large")
        self.assertEqual(
            page._placement_from_settings().shape,
            "notch",
        )
        self.assertNotIn("next update", page.position_section.accessibleName().lower())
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
        self.assertIs(page.preview_stage.island_view._state, IslandState.COMPACT)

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

    def test_preview_keeps_natural_size_and_scrolls_open_island(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1000)
        page.show()
        self.app.processEvents()
        stage = page.preview_stage
        stage.setFixedWidth(220)
        stage.set_mode("open")
        self.app.processEvents()

        expected = island_size(
            IslandState.EXPANDED,
            scale=100,
            module="now",
            style_id="float",
        )
        self.assertEqual(stage.island_surface.width(), expected.width)
        self.assertEqual(stage.island_surface.height(), expected.height)
        self.assertGreater(stage.scroll_area.horizontalScrollBar().maximum(), 0)
        self.assertEqual(stage.now_module.title.text(), "Golden Hour")
        self.assertEqual(stage.now_module.artist.text(), "PadRemote demo")
        self.assertFalse(stage.now_module.art.pixmap().isNull())
        self.assertEqual(stage.island_view.glance_label.text(), "Golden Hour")
        self.assertEqual(
            stage.island_view.glance_icon.text(),
            text("island_now_icon"),
        )
        page.close()

    def test_preview_does_not_shrink_expanded_content_below_natural_size(self):
        self.settings.set("island_scale", 75)
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1000)
        page.show()
        page.preview_stage.set_mode("open")
        self.app.processEvents()

        stage = page.preview_stage
        expected = island_size(
            IslandState.EXPANDED,
            scale=100,
            module="now",
            style_id="float",
        )
        self.assertEqual(stage.last_synced_settings["island_scale"], 75)
        self.assertEqual(stage.last_synced_settings["preview_scale"], 100)
        self.assertEqual(stage.island_surface.size().width(), expected.width)
        self.assertGreaterEqual(
            stage.island_view.module_stack.height(),
            stage.now_module.minimumSizeHint().height(),
        )
        page.close()

    def test_preview_stage_tracks_natural_height_and_top_edge_style(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1000)
        page.show()
        stage = page.preview_stage
        stage.set_mode("open")
        self.app.processEvents()
        self.assertEqual(
            stage.stage_canvas.height(),
            stage.island_surface.height() + 24,
        )
        self.assertEqual(stage.island_surface.y(), 12)

        self.settings.set("island_style", "notch")
        stage.sync_settings()
        self.assertEqual(stage.island_surface.y(), 0)
        page.close()

    def test_preview_stage_centers_island_after_layout_and_resize(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1000)
        page.show()
        self.app.processEvents()
        stage = page.preview_stage

        self.assertEqual(
            stage.stage_content.width(),
            stage.scroll_area.viewport().width(),
        )
        self.assertEqual(
            stage.island_surface.x(),
            (stage.stage_content.width() - stage.island_surface.width()) // 2,
        )

        page.resize(1200, 1000)
        self.app.processEvents()
        self.assertEqual(
            stage.stage_content.width(),
            stage.scroll_area.viewport().width(),
        )
        self.assertEqual(
            stage.island_surface.x(),
            (stage.stage_content.width() - stage.island_surface.width()) // 2,
        )
        page.close()

    def test_c35_all_styles_and_states_fit_the_reference_stage(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(1000, 1200)
        page.show()
        self.app.processEvents()
        stage = page.preview_stage

        self.assertEqual(tuple(page.style_tiles), STYLE_IDS)
        self.assertEqual(
            sum(not tile.default_badge.isHidden()
                for tile in page.style_tiles.values()),
            1,
        )
        self.assertEqual(stage.now_module.title.text(), "Golden Hour")
        self.assertEqual(stage.now_module.artist.text(), "PadRemote demo")
        self.assertFalse(stage.now_module.art.pixmap().isNull())
        image = stage.stage_canvas.grab().toImage()
        self.assertNotEqual(
            image.pixelColor(10, image.height() // 2),
            image.pixelColor(image.width() - 10, image.height() // 2),
        )

        states = (
            ("resting", IslandState.COMPACT, None),
            ("volume", IslandState.PEEK, "bar"),
            ("brightness", IslandState.PEEK, "bar"),
            ("open", IslandState.EXPANDED, None),
        )
        for style_id in STYLE_IDS:
            self.settings.set("island_style", style_id)
            for scale in (100, 125, 150):
                self.settings.set("island_scale", scale)
                stage.sync_settings()
                for mode, island_state, peek_kind in states:
                    stage.set_mode(mode)
                    size = island_size(
                        island_state,
                        scale=scale,
                        module="now",
                        style_id=style_id,
                        peek_kind=peek_kind,
                    )
                    self.assertEqual(
                        stage.island_surface.size().width(),
                        size.width,
                        f"{style_id} {mode} at {scale}%",
                    )
                    self.assertEqual(
                        stage.island_surface.size().height(),
                        size.height,
                        f"{style_id} {mode} at {scale}%",
                    )
                    self.assertEqual(
                        stage.stage_canvas.height(),
                        max(
                            ISLAND_STAGE_MIN_HEIGHT,
                            size.height + 2 * ISLAND_STAGE_PADDING,
                        ),
                        f"{style_id} {mode} at {scale}%",
                    )
                    geometry = stage.island_surface.geometry()
                    self.assertGreaterEqual(geometry.x(), 0)
                    self.assertGreaterEqual(geometry.y(), 0)
                    self.assertLessEqual(
                        geometry.right(), stage.stage_content.width() - 1,
                    )
                    self.assertLessEqual(
                        geometry.bottom(), stage.stage_content.height() - 1,
                    )
                    self.assertEqual(
                        geometry.y(),
                        0 if (
                            style_for(style_id).joined_edge
                            or style_for(style_id).shape == "bare"
                        )
                        else ISLAND_STAGE_PADDING,
                    )
        page.close()

    def test_default_style_badge_only_shows_on_float(self):
        page = IslandPage(self.settings, self.theme)
        for style_id, tile in page.style_tiles.items():
            self.assertEqual(
                tile.default_badge.isHidden(),
                style_id != "float",
                style_id,
            )
        page.close()

    def test_style_tiles_reflow_with_the_scroll_viewport(self):
        page = IslandPage(self.settings, self.theme)
        page.resize(480, 900)
        page.show()
        self.app.processEvents()
        self.app.processEvents()

        columns = {
            page.style_grid.getItemPosition(index)[1]
            for index in range(len(page.style_buttons))
        }
        self.assertEqual(len(columns), 2)
        self.assertLessEqual(
            page.style_grid_widget.width(),
            page.scroll.viewport().width(),
        )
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
