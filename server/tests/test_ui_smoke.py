import os
import tempfile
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
            with patch.object(config, "SETTINGS_PATH", Path(directory) / "settings.json"):
                window = IslandWindow()
                window._show_page(3)
                self.assertEqual(window.pages.currentIndex(), 3)
                window.close()


if __name__ == "__main__":
    unittest.main()
