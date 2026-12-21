from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from padstudio.core.settings import (
    SettingsStore,
    migrate_settings,
    reset_island_position,
)
from padstudio.ui.island.placement import (
    Placement,
    Rect,
    Screen,
    compute_rect,
    snap_placement,
    visible_fraction,
)
from padstudio.winapi.monitors import ScreenWatcher, screen_descriptors


def _screen(
    name: str, geometry: Rect, work_area: Rect, *,
    serial: str = "", model: str = "", scale: float = 1.0,
    primary: bool = False,
) -> Screen:
    return Screen(name, serial, model, geometry, work_area, scale, primary)


class _Signal:
    def __init__(self) -> None:
        self.slots = []

    def connect(self, slot) -> None:
        self.slots.append(slot)

    def disconnect(self, slot) -> None:
        self.slots.remove(slot)

    def emit(self, *args) -> None:
        for slot in tuple(self.slots):
            slot(*args)


class _FakeQtScreen:
    def __init__(self, name: str, x: int = 0, scale: float = 1.0) -> None:
        self._name = name
        self._scale = scale
        self.geometryChanged = _Signal()
        self.availableGeometryChanged = _Signal()
        self._geometry = Rect(x, 0, 1920, 1080)
        self._work = Rect(x, 0, 1920, 1040)

    def name(self):
        return self._name

    def serialNumber(self):
        return f"serial-{self._name}"

    def model(self):
        return f"model-{self._name}"

    def geometry(self):
        return self._qt_rect(self._geometry)

    def availableGeometry(self):
        return self._qt_rect(self._work)

    def devicePixelRatio(self):
        return self._scale

    @staticmethod
    def _qt_rect(rect: Rect):
        from PySide6.QtCore import QRect

        return QRect(rect.x, rect.y, rect.width, rect.height)


class _FakeQtApplication:
    def __init__(self, screens) -> None:
        self._screens = list(screens)
        self._primary = self._screens[0]
        self.screenAdded = _Signal()
        self.screenRemoved = _Signal()
        self.primaryScreenChanged = _Signal()

    def screens(self):
        return list(self._screens)

    def primaryScreen(self):
        return self._primary

    def add(self, screen):
        self._screens.append(screen)
        self.screenAdded.emit(screen)

    def remove(self, screen):
        self._screens.remove(screen)
        self.screenRemoved.emit(screen)


class PlacementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = _screen(
            "DISPLAY1",
            Rect(0, 0, 1920, 1080),
            Rect(0, 0, 1920, 1040),
            serial="one",
            model="main",
            primary=True,
        )

    def test_all_edges_alignments_and_scales_stay_in_work_area(self) -> None:
        for edge in ("top", "right", "bottom", "left"):
            for align in ("start", "center", "end"):
                for scale in (1.0, 1.25, 1.5):
                    with self.subTest(edge=edge, align=align, scale=scale):
                        rect = compute_rect(
                            Placement(
                                "primary", edge, align, 8, 800,
                                "pill", "medium",
                            ),
                            [self.screen],
                            (440, 220),
                            scale=scale,
                        )
                        self.assertEqual(
                            rect.intersection_area(self.screen.work_area),
                            rect.area,
                        )
                        self.assertEqual(visible_fraction(rect, [self.screen]), 1)

    def test_notch_uses_zero_gap_and_clamping_uses_work_area(self) -> None:
        for edge in ("top", "right", "bottom", "left"):
            rect = compute_rect(
                Placement("primary", edge, "center", 48, 0, "notch", "medium"),
                [self.screen],
                (440, 220),
            )
            if edge == "top":
                self.assertEqual(rect.y, self.screen.work_area.y)
            elif edge == "right":
                self.assertEqual(rect.right, self.screen.work_area.right)
            elif edge == "bottom":
                self.assertEqual(rect.bottom, self.screen.work_area.bottom)
            else:
                self.assertEqual(rect.x, self.screen.work_area.x)

    def test_named_monitor_uses_its_work_area_and_missing_monitor_uses_primary(self) -> None:
        secondary = _screen(
            "DISPLAY2",
            Rect(1920, 0, 1280, 1024),
            Rect(1920, 0, 1280, 984),
            serial="two",
            model="side",
        )
        placement = Placement(
            secondary.identity, "bottom", "end", 8, 0, "pill", "small",
        )
        rect = compute_rect(placement, [self.screen, secondary], (400, 200))
        self.assertEqual(rect.right, secondary.work_area.right)
        self.assertEqual(rect.bottom, secondary.work_area.bottom - 8)

        missing = Placement(
            {"name": "gone", "serial": "gone", "model": "gone"},
            "top", "center", 8, 0, "pill", "medium",
        )
        fallback = compute_rect(missing, [self.screen, secondary], (400, 200))
        self.assertEqual(fallback.y, self.screen.work_area.y + 8)

    def test_unclamped_placement_detects_offscreen_saved_offset(self) -> None:
        placement = Placement(
            "primary", "top", "start", 8, -800, "pill", "medium",
        )
        size = (440, 220)
        raw = compute_rect(placement, [self.screen], size, clamp=False)
        clamped = compute_rect(placement, [self.screen], size)
        self.assertLess(visible_fraction(raw, [self.screen]), 0.95)
        self.assertEqual(clamped.x, self.screen.work_area.x)

    def test_drag_snaps_edge_and_nearby_alignment(self) -> None:
        dragged = Rect(10, 8, 440, 220)
        current = Placement(
            "primary", "top", "center", 8, 0, "rounded", "large",
        )
        snapped = snap_placement(
            dragged, [self.screen], current, size=(440, 220),
        )
        self.assertEqual(snapped.edge, "top")
        self.assertEqual(snapped.align, "start")
        self.assertEqual(snapped.monitor, self.screen.identity)
        self.assertEqual(snapped.offset_dp, 8)

    def test_migration_preserves_legacy_positions_and_offset(self) -> None:
        positions = {
            "top_center": ("top", "center"),
            "top_left": ("top", "start"),
            "top_right": ("top", "end"),
            "bottom_center": ("bottom", "center"),
        }
        for old, expected in positions.items():
            with self.subTest(old=old):
                migrated = migrate_settings({
                    "settings_version": 2,
                    "island_position": old,
                    "island_horizontal_offset_dp": 320,
                })
                self.assertEqual(
                    (migrated["island_edge"], migrated["island_align"]),
                    expected,
                )
                self.assertEqual(migrated["island_position"], old)
                self.assertEqual(migrated["settings_version"], 3)
                self.assertEqual(migrated["island_offset_along_dp"], 320)
                self.assertEqual(
                    migrated,
                    migrate_settings(migrated),
                )

    def test_explicit_new_placement_wins_and_invalid_values_default(self) -> None:
        migrated = migrate_settings({
            "island_position": "top_left",
            "island_edge": "right",
            "island_align": "end",
            "island_offset_along_dp": 1200,
            "island_locked": "no",
            "island_size_preset": "huge",
        })
        self.assertEqual(migrated["island_edge"], "right")
        self.assertEqual(migrated["island_align"], "end")
        self.assertEqual(migrated["island_offset_along_dp"], 800)
        self.assertTrue(migrated["island_locked"])
        self.assertEqual(migrated["island_size_preset"], "medium")

    def test_atomic_update_preserves_unrelated_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                '{"look_id":"aurora","island_position":"top_right",'
                '"island_edge":"top","custom_note":"keep"}',
                encoding="utf-8",
            )
            store = SettingsStore(path)
            store.update_atomically({
                "island_edge": "bottom",
                "island_align": "center",
            })
            loaded = SettingsStore(path)
            self.assertEqual(loaded.get("look_id"), "aurora")
            self.assertEqual(loaded.get("custom_note"), "keep")
            self.assertEqual(loaded.get("island_edge"), "bottom")
            self.assertEqual(loaded.get("island_position"), "top_right")

    def test_reset_position_changes_only_placement_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                '{"look_id":"aurora","island_edge":"left",'
                '"island_align":"end","island_offset_dp":24,'
                '"island_offset_along_dp":300,"island_monitor":'
                '{"name":"DISPLAY2","serial":"two","model":"side"},'
                '"island_locked":false,"island_shape":"rounded"}',
                encoding="utf-8",
            )
            store = SettingsStore(path)
            reset_island_position(store)
            loaded = SettingsStore(path)
            self.assertEqual(loaded.get("island_edge"), "top")
            self.assertEqual(loaded.get("island_align"), "center")
            self.assertEqual(loaded.get("island_offset_dp"), 8)
            self.assertEqual(loaded.get("island_offset_along_dp"), 0)
            self.assertEqual(loaded.get("island_monitor"), "primary")
            self.assertEqual(loaded.get("look_id"), "aurora")
            self.assertFalse(loaded.get("island_locked"))
            self.assertEqual(loaded.get("island_shape"), "rounded")

    def test_screen_adapter_and_watcher_follow_monitor_changes(self) -> None:
        first = _FakeQtScreen("DISPLAY1", scale=1.0)
        second = _FakeQtScreen("DISPLAY2", x=1920, scale=1.5)
        application = _FakeQtApplication([first, second])
        screens = screen_descriptors(application)
        self.assertEqual([screen.scale for screen in screens], [1.0, 1.5])
        self.assertTrue(screens[0].primary)
        self.assertEqual(screens[1].identity["serial"], "serial-DISPLAY2")

        changes = []
        watcher = ScreenWatcher(application, lambda: changes.append(True))
        first.geometryChanged.emit()
        application.remove(second)
        second.geometryChanged.emit()
        third = _FakeQtScreen("DISPLAY3", x=1920)
        application.add(third)
        third.availableGeometryChanged.emit()
        application.primaryScreenChanged.emit(first)
        self.assertEqual(len(changes), 5)
        watcher.stop()


if __name__ == "__main__":
    unittest.main()
