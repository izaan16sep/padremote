import multiprocessing
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


def _measure_island_idle_cpu(result_pipe) -> None:
    import psutil
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    from padserver import config
    from padstudio.ui.app import IslandWindow

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        with (
            patch.object(config, "SETTINGS_PATH", root / "settings.json"),
            patch.object(
                config, "ISLAND_NOTES_PATH", root / "island" / "notes.json",
            ),
            patch.object(
                config, "ISLAND_SHELF_PATH", root / "island" / "shelf.json",
            ),
            patch.object(config, "APPS_PATH", root / "apps.json"),
            patch.object(config, "STUDIO_TOKEN_PATH", root / "studio.token"),
        ):
            window = IslandWindow()
            window.show()
            app.processEvents()
            process = psutil.Process()
            process.cpu_percent(None)
            idle_loop = QEventLoop()
            QTimer.singleShot(5000, idle_loop.quit)
            idle_loop.exec()
            cpu_percent = process.cpu_percent(None)
            window.close()
    result_pipe.send(cpu_percent)
    result_pipe.close()


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class StudioUiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls._base_palette = cls.app.palette()
        cls._base_stylesheet = cls.app.styleSheet()

    def setUp(self) -> None:
        self.app.setPalette(self._base_palette)
        self.app.setStyleSheet(self._base_stylesheet)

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
                self.assertEqual(window.windowTitle(), "PadRemote Studio")
                self.assertEqual(
                    window.shell.router.page_ids,
                    (
                        "home", "phone", "island", "looks", "widgets",
                        "wallpapers", "tools", "scenes", "settings",
                    ),
                )
                for page_id in window.shell.router.page_ids:
                    self.assertIsNotNone(window.shell.navigate(page_id))
                self.assertEqual(window.shell.router.current_id, "settings")
                island_page = window.shell.router.page("island")
                self.assertIsNone(island_page._settings_watcher)
                window.shell.navigate("island")
                self.assertIsNotNone(island_page._settings_watcher)
                window.close()
                self.assertIsNone(island_page._settings_watcher)

    def test_initial_page_and_memory_are_persisted(self):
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
                patch.object(config, "DATA_DIR", root / "data"),
            ):
                first = StudioWindow("phone")
                self.assertEqual(first.shell.router.current_id, "phone")
                first.resize(1000, 680)
                first.shell.navigate("tools")
                first.close()
                second = StudioWindow()
                self.assertEqual(second.shell.router.current_id, "tools")
                self.assertTrue(second.settings.get("studio_geometry"))
                second.close()

    def test_island_states_and_modules_switch_without_server(self):
        from padserver import config
        from padstudio.core.settings import SettingsStore
        from padstudio.ui.app import IslandWindow
        from padstudio.ui.island.state import IslandState

        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            settings.set("ui_reduce_motion", "on")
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
                window = IslandWindow(
                    settings=settings,
                    style_applier=lambda _window: False,
                )
                self.assertEqual(window.machine.state, IslandState.COMPACT)
                window.controller.click()
                self.assertEqual(window.machine.state, IslandState.EXPANDED)
                self.assertIs(
                    window.view.module_stack.currentWidget(),
                    window.view.modules["phone"],
                )
                self.assertTrue(window.controller.select_tab("now"))
                self.assertIs(
                    window.view.module_stack.currentWidget(),
                    window.view.modules["now"],
                )
                window.controller.escape()
                self.assertEqual(window.machine.state, IslandState.COMPACT)
                window.close()

    @unittest.skipUnless(sys.platform == "win32", "measures Windows Island idle CPU")
    def test_island_collapsed_idle_cpu_stays_under_one_percent(self):
        context = multiprocessing.get_context("spawn")
        result_pipe, child_pipe = context.Pipe(duplex=False)
        process = context.Process(
            target=_measure_island_idle_cpu,
            args=(child_pipe,),
        )
        process.start()
        child_pipe.close()
        self.assertTrue(result_pipe.poll(30), "Island CPU sample timed out")
        cpu_percent = result_pipe.recv()
        process.join()
        self.assertEqual(process.exitcode, 0)
        self.assertLess(cpu_percent, 1.0)


if __name__ == "__main__":
    unittest.main()
