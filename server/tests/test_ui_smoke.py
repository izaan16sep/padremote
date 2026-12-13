import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class StudioUiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_studio_window_builds_all_pages(self):
        from padserver import config
        from padstudio.ui.app import StudioWindow

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(config, "SETTINGS_PATH", root / "settings.json"),
                patch.object(
                    config, "NATIVE_SETTINGS_JOURNAL_PATH",
                    root / "settings_journal.json",
                ),
            ):
                window = StudioWindow()
                self.assertEqual(window.windowTitle(), "padstudio")
                tabs = window.centralWidget()
                self.assertEqual(tabs.count(), 7)
                tabs.setCurrentIndex(4)
                self.assertEqual(tabs.currentIndex(), 4)
                window.close()

    def test_island_pages_switch_without_server(self):
        from padserver import config
        from padstudio.ui.app import IslandWindow

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(config, "SETTINGS_PATH", Path(directory) / "settings.json"),
                patch.object(
                    config, "ISLAND_NOTES_PATH",
                    Path(directory) / "island" / "notes.json",
                ),
                patch.object(
                    config, "ISLAND_SHELF_PATH",
                    Path(directory) / "island" / "shelf.json",
                ),
                patch.object(config, "APPS_PATH", Path(directory) / "apps.json"),
            ):
                window = IslandWindow()
                self.assertFalse(window._expanded)
                self.assertEqual(window.widget_timer.interval(), 1000)
                window._show_page(3)
                self.assertEqual(window.pages.currentIndex(), 3)
                window.close()

    @unittest.skipUnless(sys.platform == "win32", "measures Windows Island idle CPU")
    def test_island_collapsed_idle_cpu_stays_under_one_percent(self):
        import psutil

        from padserver import config
        from padstudio.ui.app import IslandWindow

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(config, "SETTINGS_PATH", Path(directory) / "settings.json"),
                patch.object(
                    config, "ISLAND_NOTES_PATH",
                    Path(directory) / "island" / "notes.json",
                ),
                patch.object(
                    config, "ISLAND_SHELF_PATH",
                    Path(directory) / "island" / "shelf.json",
                ),
                patch.object(config, "APPS_PATH", Path(directory) / "apps.json"),
                patch.object(
                    config, "STUDIO_TOKEN_PATH", Path(directory) / "studio.token",
                ),
            ):
                window = IslandWindow()
                window.show()
                self.app.processEvents()
                time.sleep(2)
                self.app.processEvents()
                process = psutil.Process()
                process.cpu_percent(None)
                started = time.monotonic()
                while time.monotonic() - started < 5:
                    self.app.processEvents()
                    time.sleep(0.01)
                cpu_percent = process.cpu_percent(None)
                window.close()
        self.assertLess(cpu_percent, 1.0)


if __name__ == "__main__":
    unittest.main()
