from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from padstudio.core.tool_rules import primary_action_for_state, status_from_flags
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.kit.banner import Banner
from padstudio.ui.kit.collapsible import Collapsible
from padstudio.ui.kit.search_field import SearchField
from padstudio.ui.kit.status_chip import StatusChip
from padstudio.ui.kit.thumb_grid import ThumbnailCache, ThumbGrid
from padstudio.ui.kit.tool_card import ToolCard
from padstudio.ui.theme_manager import ThemeManager


ROOT = Path(__file__).resolve().parents[1]


class _TokenTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        self._previous_palette = self.app.palette()
        self._previous_stylesheet = self.app.styleSheet()
        self._previous_theme_manager = ThemeManager._instance
        self._temp = tempfile.TemporaryDirectory()
        root = Path(self._temp.name)
        self.manager = ThemeManager(
            LookLibrary(ROOT / "padstudio" / "data" / "looks", root / "custom")
        )
        self.manager.attach(self.app)
        self.manager.apply("midnight")

    def tearDown(self) -> None:
        self.manager._cancel_dynamic()
        self.app.setPalette(self._previous_palette)
        self.app.setStyleSheet(self._previous_stylesheet)
        ThemeManager._instance = self._previous_theme_manager
        self.app.processEvents()
        self._temp.cleanup()


class StatusChipTests(_TokenTestCase):
    def test_four_states_have_text_shape_and_accessible_name(self) -> None:
        shapes = set()
        roles = set()
        for state, label in (
            ("not_installed", "Not installed"),
            ("installed", "Installed"),
            ("running", "Running"),
            ("error", "Error"),
        ):
            chip = StatusChip(state, self.manager)
            self.assertEqual(chip.status, state)
            self.assertEqual(chip.text(), label)
            self.assertEqual(chip.accessibleName(), label)
            self.assertTrue(chip.accessibleDescription())
            self.assertTrue(chip.shape_kind)
            self.assertGreaterEqual(chip.height(), 28)
            shapes.add(chip.shape_kind)
            roles.add(chip.color_role)
            chip.close()
        self.assertEqual(len(shapes), 4)
        self.assertEqual(len(roles), 4)

    def test_accepts_label_alias_and_repaints_on_theme_change(self) -> None:
        chip = StatusChip("Running", self.manager)
        self.assertEqual(chip.status, "running")
        result = self.manager.apply("paper")
        self.assertFalse(result.rejected)
        self.app.processEvents()
        self.assertEqual(chip.color_role, "success")
        self.assertEqual(chip.text(), "Running")
        chip.close()


class ToolCardTests(_TokenTestCase):
    def test_state_to_button_table(self) -> None:
        cases = (
            ("not_installed", True, True, "install", "Install"),
            ("installed", True, True, "start", "Start"),
            ("running", True, True, "stop", "Stop"),
            ("running", False, True, "open_settings", "Open settings"),
            ("not_installed", False, True, "install", "Install"),
        )
        for state, can_stop, start_ok, expected_action, expected_label in cases:
            card = ToolCard(
                "yasb", "YASB", "Status bar", self.manager,
                status=state, can_stop=can_stop, supports_start=start_ok,
            )
            self.assertEqual(card.action_id, expected_action)
            self.assertEqual(card.action_button.text(), expected_label)
            self.assertNotEqual(
                card.action_id == "start" and state == "not_installed",
                True,
            )
            card.close()
        # Explicit pure table: no Start for missing tools under any flag combo.
        for can_stop in (False, True):
            for start_ok in (False, True):
                action, _label_key, _enabled = primary_action_for_state(
                    "not_installed", can_stop=can_stop, supports_start=start_ok,
                )
                self.assertNotEqual(action, "start")
                self.assertEqual(action, "install")

    def test_running_without_stop_shows_message_not_dead_button(self) -> None:
        card = ToolCard(
            "zebar", "Zebar", "Bar", self.manager, status="running", can_stop=False,
        )
        self.assertEqual(card.action_button.text(), "Open settings")
        self.assertTrue(card.action_button.isEnabled())
        self.assertTrue(card.note_label.isVisible() is False)  # hidden until shown
        card.show()
        self.assertTrue(card.note_label.isVisible())
        self.assertEqual(card.note_label.text(), "Running. Close it on the PC.")
        card.close()

    def test_note_clears_when_following_state_has_no_note(self) -> None:
        card = ToolCard("powertoys", "PowerToys", "Utilities", self.manager)
        card.show()
        card.set_status("error", note="PowerToys: could not read the install folder.")
        self.assertTrue(card.note_label.isVisible())
        self.assertIn("PowerToys", card.note_label.text())
        card.set_status("installed")
        self.assertEqual(card.note_label.text(), "")
        self.assertFalse(card.note_label.isVisible())
        self.assertEqual(card.action_id, "start")
        self.assertEqual(card.action_button.text(), "Start")
        self.assertTrue(card.action_button.isEnabled())
        card.close()

    def test_emits_action_signal_and_island_overlay_special_case(self) -> None:
        card = ToolCard("rainmeter", "Rainmeter", "Skins", self.manager, status="installed")
        events: list[tuple[str, str]] = []
        card.actionTriggered.connect(lambda tid, act: events.append((tid, act)))
        card.action_button.click()
        self.assertEqual(events, [("rainmeter", "start")])
        island = ToolCard(
            "padremote_island", "PadRemote Island", "Island", self.manager,
            status="running", can_stop=False,
        )
        self.assertEqual(island.action_button.text(), "Open settings")
        self.assertNotEqual(island.note_label.text(), "Running. Close it on the PC.")
        card.close()
        island.close()
        self.assertEqual(status_from_flags(True, True), "running")
        self.assertEqual(status_from_flags(True, False), "installed")
        self.assertEqual(status_from_flags(False, False), "not_installed")


class BannerVariantTests(_TokenTestCase):
    def test_info_warning_error_variants_and_actions(self) -> None:
        clicked = []
        for variant in ("info", "warning", "error"):
            banner = Banner(
                f"{variant} message", self.manager,
                (("OK", lambda _c=False, v=variant: clicked.append(v)),),
                variant=variant,
            )
            self.assertEqual(banner.property("variant"), variant)
            self.assertEqual(len(banner.buttons), 1)
            self.assertIsNotNone(banner.icon.pixmap())
            banner.buttons[0].click()
            self.assertIn(variant, clicked)
            banner.set_variant("info")
            self.assertEqual(banner.variant, "info")
            banner.close()


class SearchAndCollapsibleTests(_TokenTestCase):
    def test_search_field_signals_and_accessibility(self) -> None:
        field = SearchField()
        events = []
        field.search_changed.connect(events.append)
        field.setText("zeb")
        self.assertEqual(events[-1], "zeb")
        self.assertTrue(field.placeholderText())
        self.assertTrue(field.accessibleName())
        self.assertTrue(field.accessibleDescription())
        self.assertGreaterEqual(field.height(), 28)
        field.close()

    def test_collapsible_toggles_content(self) -> None:
        box = Collapsible("Available to install", expanded=False, theme_manager=self.manager)
        child = SearchField()
        box.add_widget(child)
        box.show()
        self.assertFalse(box.content.isVisible())
        self.assertFalse(child.isVisible())
        box.header.click()
        self.assertTrue(box.is_expanded())
        self.assertTrue(box.content.isVisible())
        self.assertTrue(child.isVisible())
        box.close()


class ThumbGridTests(_TokenTestCase):
    def _make_image(self, path: Path, color=(180, 90, 40)) -> Path:
        from PIL import Image

        Image.new("RGB", (900, 500), color).save(path, "PNG")
        return path

    def test_cache_is_256px_and_reuses_entries(self) -> None:
        path = self._make_image(Path(self._temp.name) / "one.png")
        cache = ThumbnailCache()
        first = cache.get(path)
        self.assertIsNotNone(first)
        self.assertEqual(cache.decode_count, 1)
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(first)) as img:
            self.assertEqual(img.width, 256)
            self.assertEqual(round(img.height), 144)
        second = cache.get(path)
        self.assertEqual(first, second)
        self.assertEqual(cache.decode_count, 1)

    def test_cache_is_lru_bounded(self) -> None:
        root = Path(self._temp.name)
        paths = [
            self._make_image(root / f"lru{i}.png", (60 + i * 20, 80, 140))
            for i in range(3)
        ]
        cache = ThumbnailCache(max_items=2)
        self.assertIsNotNone(cache.get(paths[0]))
        self.assertIsNotNone(cache.get(paths[1]))
        self.assertIsNotNone(cache.get(paths[0]))  # refresh first as recently used
        self.assertIsNotNone(cache.get(paths[2]))  # evicts paths[1]
        self.assertEqual(cache.decode_count, 3)
        cache.get(paths[0])
        self.assertEqual(cache.decode_count, 3)
        cache.get(paths[1])
        self.assertEqual(cache.decode_count, 4)

    def test_lazy_worker_thread_and_cache_reuse(self) -> None:
        root = Path(self._temp.name)
        items = []
        for i in range(4):
            p = self._make_image(root / f"w{i}.png", (50 + i * 40, 100, 150))
            items.append(type("Item", (), {"id": f"id{i}", "name": f"W{i}", "path": p})())

        grid = ThumbGrid(self.manager)
        ui_thread = threading.get_ident()
        decode_threads: set[int] = set()
        original_decode = grid.cache.decode

        def recording_decode(path):
            decode_threads.add(threading.get_ident())
            return original_decode(path)

        grid.cache.decode = recording_decode
        try:
            grid.set_items(items)
            grid.show()
            self.app.processEvents()
            self.assertTrue(grid.wait_for_thumbnails(self.app, 4000))
            self.assertTrue(all(
                cell[1].pixmap is not None for cell in grid._cells.values()
            ))
            self.assertTrue(decode_threads)
            self.assertNotIn(ui_thread, decode_threads)
            for cell in grid._cells.values():
                tile = cell[1]
                self.assertAlmostEqual(
                    tile.heightForWidth(320) / 320, 9 / 16, places=2,
                )
            # Second pass reuses the cache without decoding again.
            decodes_before = grid.cache.decode_count
            grid._cells[next(iter(grid._cells))][1].pixmap = None
            grid.load_visible()
            self.assertTrue(grid.wait_for_thumbnails(self.app, 2000))
            self.assertEqual(grid.cache.decode_count, decodes_before)

            selected = []
            grid.selected.connect(selected.append)
            grid.select("id1")
            self.assertEqual(grid.selected_id, "id1")
            self.assertEqual(selected, ["id1"])
            self.assertTrue(grid._cells["id1"][1].selected)
            grid.set_current("id2")
            self.assertTrue(grid._cells["id2"][1].current)
            grid.resize(900, 600)
            self.app.processEvents()
            for _, tile, _, _ in grid._cells.values():
                self.assertGreater(tile.width(), 0)
                self.assertAlmostEqual(
                    tile.height() / tile.width(), 9 / 16, places=2,
                )
            grid.shutdown()
            grid.shutdown()  # idempotent
            self.assertEqual(grid.pending_count(), 0)
        finally:
            grid.shutdown()
            grid.close()

    def test_token_files_have_no_colour_literals(self) -> None:
        import re
        kit_dir = ROOT / "padstudio" / "ui" / "kit"
        for name in (
            "status_chip.py", "tool_card.py", "thumb_grid.py",
            "search_field.py", "collapsible.py", "banner.py",
        ):
            text_value = (kit_dir / name).read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(", text_value), name,
            )


if __name__ == "__main__":
    unittest.main()
