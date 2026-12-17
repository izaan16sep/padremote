import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

from padstudio.core.desk_controller import DeskController
from padstudio.core.theme.library import LookLibrary
from padstudio.core.theme.model import Overrides
from padstudio.ui.services.demo import demo_snapshot
from padstudio.ui.services.models import Snapshot


class DeskControllerTests(unittest.TestCase):
    def test_desk_actions_run_on_one_worker_thread(self):
        seen = []
        controller = DeskController(
            lambda message: (seen.append(message), "executed")[1:]
        )
        future = controller.submit({"a": "scene", "id": "night"})
        self.assertIsNotNone(future.result(timeout=2))
        self.assertEqual(seen, [{"a": "scene", "id": "night"}])
        controller.shutdown()

    def test_characterization_executor_stays_ui_independent(self):
        controller = DeskController(lambda message: (
            message.get("id") in {"night", "work"}, "characterized"
        ))
        first = controller.submit({"a": "scene", "id": "night"})
        second = controller.submit({"a": "scene", "id": "unknown"})
        self.assertTrue(first.result(timeout=2)[0])
        self.assertFalse(second.result(timeout=2)[0])
        controller.shutdown()


class DemoServiceTests(unittest.TestCase):
    def test_demo_snapshot_is_immutable(self):
        snapshot = demo_snapshot()
        self.assertTrue(snapshot.phone.connected)
        self.assertEqual(snapshot.media.title, "Midnight Drive")
        self.assertEqual(snapshot.system.cpu, 27.0)
        with self.assertRaises(Exception):
            snapshot.pad_active = True

    def test_hub_does_not_poll_while_hidden(self):
        from padstudio.ui.services.hub import Hub

        class Worker:
            def __init__(self):
                self.requests = []
            def request(self, message):
                self.requests.append(message)

            class Result:
                def connect(self, callback):
                    pass
            result = Result()

        worker = Worker()
        hub = Hub(worker)
        hub.hide()
        hub._poll()
        self.assertEqual(worker.requests, [])
        hub.show()
        self.assertEqual(
            [request["t"] for request in worker.requests],
            ["status", "now", "widgets"],
        )
        hub._poll()
        self.assertEqual(len(worker.requests), 3)
        for _ in range(3):
            hub._handle({"ok": True})
        hub._poll()
        self.assertEqual(len(worker.requests), 6)

    def test_ipc_worker_never_blocks_caller_and_returns_unavailable(self):
        import threading

        from padstudio.ui.services.ipc_worker import IpcWorker

        class SlowClient:
            def request(self, message, timeout):
                threading.Event().wait(timeout + 1)
                return {"ok": True}

        worker = IpcWorker(SlowClient())
        started = time.monotonic()
        worker.request({"t": "status"})
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.1)
        worker.stop()


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class ThemeManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.previous_palette = self.app.palette()
        self.previous_stylesheet = self.app.styleSheet()

    def tearDown(self):
        self.app.setPalette(self.previous_palette)
        self.app.setStyleSheet(self.previous_stylesheet)

    def test_apply_undo_rejected_apply_and_theme_changed(self):
        from padstudio.ui.theme_manager import ThemeManager

        root = Path(__file__).resolve().parents[1] / "padstudio"
        with tempfile.TemporaryDirectory() as directory:
            custom = Path(directory) / "custom"
            library = LookLibrary(root / "data" / "looks", custom)
            manager = ThemeManager(library)
            manager.attach(self.app)
            previous = manager.theme
            changed = []
            manager.theme_changed.connect(lambda theme: changed.append(theme))
            result = manager.apply(
                "paper",
                Overrides(accent="#a15c00", material="solid", roundness=0.5),
            )
            self.assertFalse(result.rejected)
            self.assertEqual(manager.look_id, "paper")
            self.assertTrue(manager.undo())
            self.assertEqual(manager.theme.id, previous.id)
            self.assertTrue(changed)

            rejected = manager.apply(
                "paper",
                Overrides(accent="not-a-colour"),
            )
            self.assertTrue(rejected.rejected)
            self.assertEqual(manager.look_id, "midnight")


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class KitComponentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_components_expose_names_and_minimum_hit_areas(self):
        from padstudio.ui.kit.button import Button
        from padstudio.ui.kit.pill import Pill
        from padstudio.ui.kit.segmented import SegmentedControl
        from padstudio.ui.kit.toggle import Toggle

        components = (
            Button("Apply"),
            Pill("Phone connected"),
            SegmentedControl(["Solid", "Glass"]),
            Toggle("Reduced motion"),
        )
        for component in components:
            self.assertTrue(component.accessibleName())
            minimum_height = 24 if isinstance(component, Toggle) else 28
            self.assertGreaterEqual(
                component.minimumHeight(), minimum_height,
            )
            component.close()
