from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from padstudio.core.clipboard import ClipboardHistory
from padstudio.core.island_state import PeekController, PointerActivity
from padstudio.core.launcher import Launcher
from padstudio.core.media import dominant_accent
from padstudio.core.productivity import (
    PomodoroTimer, ProductivityStore, Stopwatch, TimerList,
)
from padstudio.core.settings import migrate_settings
from padstudio.core.shelf import FileShelf, metadata_for_paths
from padstudio.winapi import launcher as launcher_api
from padstudio.winapi.clipboard import clipboard_is_sensitive
from padstudio.winapi.notifications import (
    island_notification_verdict, current_package_identity,
)

try:
    from PIL import Image
except ImportError:
    Image = None


class IslandStateTests(unittest.TestCase):
    def test_track_peek_is_suppressed_while_pointer_is_active(self):
        peek = PeekController(duration_s=3)
        self.assertFalse(peek.start(10, pad_active=True))
        self.assertFalse(peek.active(10))

    def test_peek_expires_and_pointer_activity_uses_move_counter(self):
        peek = PeekController(duration_s=3)
        activity = PointerActivity(active_window_s=2)
        activity.observe(0, 10)
        self.assertTrue(activity.is_active(11))
        self.assertFalse(activity.is_active(12))
        self.assertTrue(peek.start(12, pad_active=False))
        self.assertTrue(peek.active(14))
        self.assertFalse(peek.active(15))

    @unittest.skipIf(Image is None, "Pillow is an optional server package.")
    def test_album_art_accent_is_extracted_from_a_bounded_image(self):
        image = BytesIO()
        Image.new("RGB", (16, 16), (20, 80, 160)).save(image, format="PNG")
        self.assertEqual(dominant_accent(image.getvalue()), "#1450a0")
        self.assertIsNone(dominant_accent(b"x" * 30_721))


class ProductivityTests(unittest.TestCase):
    def test_timer_completion_is_due_time_driven(self):
        timers = TimerList()
        timers.add(5, "Tea", now=100)
        self.assertEqual(timers.remaining(now=102), [("Tea", 3)])
        self.assertEqual(timers.pop_finished(now=104), [])
        self.assertEqual(timers.pop_finished(now=105), ["Tea"])
        self.assertEqual(timers.remaining(now=105), [])
        with self.assertRaises(ValueError):
            timers.add(0, now=0)

    def test_stopwatch_start_pause_resume_and_reset(self):
        stopwatch = Stopwatch()
        self.assertEqual(stopwatch.elapsed(now=10), 0)
        stopwatch.start(now=10)
        self.assertEqual(stopwatch.elapsed(now=13), 3)
        stopwatch.pause(now=14)
        self.assertEqual(stopwatch.elapsed(now=100), 4)
        stopwatch.start(now=20)
        self.assertEqual(stopwatch.elapsed(now=22), 6)
        stopwatch.reset()
        self.assertEqual(stopwatch.elapsed(now=23), 0)

    def test_notes_and_todos_round_trip_with_bounded_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "island" / "notes.json"
            store = ProductivityStore(path)
            self.assertTrue(store.add_note("  note  "))
            self.assertTrue(store.add_todo("  task  "))
            todo_id = store.todos[0]["id"]
            self.assertTrue(store.set_todo_done(todo_id, True))
            loaded = ProductivityStore(path)
            self.assertEqual(loaded.notes, ["note"])
            self.assertEqual(loaded.todos[0]["text"], "task")
            self.assertTrue(loaded.todos[0]["done"])

    def test_pomodoro_cycles_break_long_break_and_pause_with_fake_clock(self):
        timer = PomodoroTimer(focus_s=25 * 60, break_s=5 * 60,
                              long_break_s=15 * 60, cycles=4)
        now = 100.0
        timer.start(now=now)
        self.assertEqual(timer.phase, "focus")
        self.assertEqual(timer.remaining(now=now), 1500)
        now += 60
        timer.pause(now=now)
        self.assertEqual(timer.remaining(now=now + 999), 1440)
        now += 999
        timer.start(now=now)
        for cycle in range(1, 5):
            now += timer.remaining(now=now)
            events = timer.advance(now=now)
            self.assertIn("focus_done", events)
            self.assertEqual(timer.completed_focus, cycle)
            if cycle < 4:
                self.assertEqual(timer.phase, "break")
                self.assertIn("break", events)
                now += timer.remaining(now=now)
                events = timer.advance(now=now)
                self.assertIn("break_done", events)
                self.assertEqual(timer.phase, "focus")
            else:
                self.assertEqual(timer.phase, "long_break")
                self.assertIn("long_break", events)
                self.assertEqual(timer.remaining(now=now), 900)
                now += timer.remaining(now=now)
                events = timer.advance(now=now)
                self.assertIn("long_break_done", events)
                self.assertEqual(timer.phase, "focus")
        timer.reset()
        self.assertEqual(timer.phase, "idle")
        self.assertEqual(timer.completed_focus, 0)

    def test_clipboard_history_caps_items_keeps_pinned_and_memory_only(self):
        history = ClipboardHistory(enabled=False)
        self.assertFalse(history.add("private"))
        self.assertEqual(history.items, [])
        history.enabled = True
        self.assertFalse(history.add("secret", excluded=True))
        self.assertFalse(history.add(""))
        for index in range(30):
            self.assertTrue(history.add(f"item-{index}"))
        self.assertEqual(len(history.items), 25)
        self.assertEqual(history.items[0], "item-29")
        self.assertNotIn("item-0", history.items)
        self.assertTrue(history.pin("item-29"))
        self.assertTrue(history.is_pinned("item-29"))
        for index in range(30, 60):
            history.add(f"item-{index}")
        self.assertEqual(len(history.items), 25)
        self.assertIn("item-29", history.items)
        self.assertEqual(history.preview("a" * 100), "a" * 79 + "…")
        self.assertEqual(history.preview("  a   b  "), "a b")
        self.assertTrue(history.unpin("item-29"))
        self.assertFalse(history.is_pinned("item-29"))
        history.clear()
        self.assertEqual(history.items, [])
        self.assertEqual(history.pinned, [])
        self.assertFalse(hasattr(history, "path"))

    def test_shelf_caps_paths_reports_missing_and_never_reads_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            existing = root / "notes.txt"
            existing.write_text("TOP SECRET CONTENT", encoding="utf-8")
            missing = root / "gone.png"
            metadata = metadata_for_paths([str(existing), str(missing)])
            self.assertEqual(metadata[0]["name"], "notes.txt")
            self.assertFalse(metadata[0]["missing"])
            self.assertEqual(metadata[0]["icon"], "app-window")
            self.assertTrue(metadata[1]["missing"])
            self.assertEqual(metadata[1]["icon"], "image")
            with patch.object(
                Path, "read_text", side_effect=AssertionError("content read"),
            ):
                metadata = metadata_for_paths([str(existing)])
                self.assertEqual(metadata[0]["name"], "notes.txt")
            shelf_path = root / "island" / "shelf.json"
            shelf = FileShelf(shelf_path)
            self.assertTrue(shelf.add(str(existing)))
            self.assertFalse(shelf.add(str(existing)))
            for index in range(45):
                shelf.add(str(root / f"file-{index}.txt"))
            self.assertEqual(len(shelf.paths), 40)
            self.assertEqual(shelf.paths[0], str(root / "file-44.txt"))
            self.assertNotIn(str(existing), shelf.paths)
            loaded = FileShelf(shelf_path)
            self.assertEqual(loaded.paths, shelf.paths)
            self.assertTrue(loaded.remove(str(root / "file-44.txt")))
            self.assertFalse(loaded.remove(str(root / "file-44.txt")))
            loaded.clear()
            self.assertEqual(FileShelf(shelf_path).paths, [])

    def test_settings_migration_preserves_module_order_and_new_defaults(self):
        migrated = migrate_settings({
            "island_modules": ["home", "bogus", "controls"],
            "island_clipboard_enabled": "yes",
            "island_timer_beep": 1,
            "island_timer_preset_minutes": 99999,
        })
        self.assertEqual(migrated["island_modules"], ["home", "controls"])
        self.assertIs(migrated["island_clipboard_enabled"], False)
        self.assertIs(migrated["island_timer_beep"], False)
        self.assertEqual(migrated["island_timer_preset_minutes"], 1440)
        defaults = migrate_settings({})
        self.assertEqual(defaults["island_modules"], ["phone", "now", "system"])
        self.assertIs(defaults["island_clipboard_enabled"], False)
        self.assertIs(defaults["island_timer_beep"], False)
        self.assertEqual(defaults["island_timer_preset_minutes"], 5)
        from padstudio.ui.island.state import MODULES
        self.assertEqual(
            MODULES,
            (
                "phone", "now", "system", "home", "controls", "apps",
                "settings", "timers", "clipboard", "shelf", "scenes",
            ),
        )


class FakeFunction:
    def __init__(self, function) -> None:
        self.function = function

    def __call__(self, *args):
        return self.function(*args)


class WindowsWrapperTests(unittest.TestCase):
    def test_clipboard_marker_excludes_sensitive_text(self):
        user32 = type("FakeUser32", (), {})()
        user32.RegisterClipboardFormatW = FakeFunction(lambda name: 7)
        user32.IsClipboardFormatAvailable = FakeFunction(lambda value: 1)
        user32.GetClipboardData = FakeFunction(
            lambda value: self.fail("exclude marker needs no payload read")
        )
        self.assertTrue(clipboard_is_sensitive(user32, object()))

    def test_notification_poc_reports_unavailable_without_package_identity(self):
        kernel32 = type("FakeKernel32", (), {})()
        kernel32.GetCurrentPackageFullName = FakeFunction(lambda length, name: 15700)
        self.assertIsNone(current_package_identity(kernel32))
        self.assertIn(
            "unpackaged build",
            island_notification_verdict(kernel32),
        )

    def test_start_menu_search_is_bounded_to_shortcuts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shortcut = root / "Notepad.lnk"
            shortcut.touch()
            (root / "Ignore.txt").touch()
            self.assertEqual(
                Launcher().start_menu_shortcuts((root,)),
                {"Notepad": str(shortcut)},
            )

    def test_shelf_path_opening_uses_windows_wrapper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "shelf.txt"
            path.touch()
            startfile = FakeFunction(lambda target: None)
            with (
                patch.object(launcher_api.sys, "platform", "win32"),
                patch.object(launcher_api.os, "startfile", startfile, create=True),
            ):
                self.assertTrue(launcher_api.open_path(str(path)))
            self.assertEqual(startfile.function.__name__, "<lambda>")
