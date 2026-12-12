from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from padstudio.core.island_state import PeekController, PointerActivity
from padstudio.core.launcher import Launcher
from padstudio.core.media import dominant_accent
from padstudio.core.productivity import ProductivityStore, Stopwatch, TimerList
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
