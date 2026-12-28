from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow

from padstudio.core.island_profiles import (
    IslandProfileStore, PROFILE_KEYS, PROFILE_MAX_FILES,
)
from padstudio.core.scenes import (
    SCENE_MAX_FILES, Scene, SceneExecutor, SceneStep, SceneStore,
    validate_scene,
)
from padstudio.core.settings import DEFAULTS, SettingsStore
from padstudio.core.studio_commands import StudioCommandDispatcher
from padstudio.core.studio_lifecycle import BackgroundExitMonitor
from padstudio.core.studio_server import (
    StudioCommandServer, send_studio_command, studio_server_name,
)
from padstudio.core.theme.library import LookLibrary
from padstudio.core.triggers import Trigger, TriggerEngine
from padstudio.ui.pages.settings import SettingsPage
from padstudio.ui.services.ipc_worker import IpcWorker
from padstudio.ui.studio import StudioWindow


class SceneStorageTests(unittest.TestCase):
    def test_scene_store_round_trip_and_supported_step_kinds(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SceneStore(Path(directory))
            scene = Scene(
                "m39-test", "Test scene", (
                    SceneStep("look", "midnight"),
                    SceneStep("island_profile", "profile-day"),
                    SceneStep("wallpaper", "0123456789abcdef"),
                    SceneStep("taskbar", "false"),
                    SceneStep("tool", {"id": "rainmeter", "action": "start"}),
                ),
                summary="A profile and look.",
                on_error="rollback",
            )
            store.save(scene)
            loaded = store.get("m39-test")
            self.assertEqual(loaded, validate_scene(scene))
            self.assertEqual(loaded.steps[0], SceneStep("look", "midnight"))
            self.assertEqual(
                loaded.steps[-1].value,
                {"id": "rainmeter", "action": "start"},
            )

    def test_scene_store_refuses_invalid_scenes_and_custom_scene_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SceneStore(Path(directory))
            with self.assertRaises(ValueError):
                store.save(Scene("Bad ID", "Bad", (SceneStep("theme", "dark"),)))
            for index in range(SCENE_MAX_FILES):
                (Path(directory) / f"existing-{index}.json").write_text(
                    "{}", encoding="utf-8",
                )
            with self.assertRaises(ValueError):
                store.save(Scene(
                    "at-limit", "At limit", (SceneStep("theme", "dark"),),
                ))

    def test_scene_store_does_not_load_files_past_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SceneStore(Path(directory))
            store.save(Scene(
                "z-last", "Last", (SceneStep("theme", "dark"),),
            ))
            for index in range(SCENE_MAX_FILES):
                (Path(directory) / f"a-{index:02}.json").write_text(
                    (
                        '{"schema":1,"id":"a-%02d","name":"Earlier",'
                        '"steps":[{"action":"theme","value":"dark"}]}'
                    ) % index,
                    encoding="utf-8",
                )
            self.assertIsNone(store.get("z-last"))

    def test_scene_rollback_reverts_look_and_profile_handlers(self):
        states = {"look": "midnight", "profile": "default"}
        history = {"look": [], "profile": []}

        def change(key, value):
            if value is None:
                states[key] = history[key].pop()
                return True
            history[key].append(states[key])
            states[key] = value
            return True

        def fail(value):
            return value is None

        executor = SceneExecutor({
            "look": lambda value: change("look", value),
            "island_profile": lambda value: change("profile", value),
            "theme": fail,
        })
        scene = Scene("rollback", "Rollback", (
            SceneStep("look", "paper"),
            SceneStep("island_profile", "profile-work"),
            SceneStep("theme", "dark"),
        ))
        self.assertFalse(executor.apply(scene))
        self.assertEqual(states, {"look": "midnight", "profile": "default"})
        self.assertFalse(executor.rollback_errors)

    def test_scene_rollback_restores_live_wallpaper_pause_state(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            calls = []

            class WallpaperAdapter:
                def control(self, action):
                    calls.append(action)
                    return SimpleNamespace(ok=True, message="")

            handler = SimpleNamespace(
                settings=settings,
                wallpaper_adapter=WallpaperAdapter(),
                scene_error="",
                _scene_history={},
                _save_setting=StudioWindow._save_setting,
            )
            handler._scene_history_push = lambda key, value: (
                handler._scene_history.setdefault(key, []).append(value)
            )
            handler._scene_history_pop = lambda key: (
                handler._scene_history.get(key, []).pop()
                if handler._scene_history.get(key) else None
            )
            executor = SceneExecutor({
                "wallpaper_pause": lambda value:
                    StudioWindow._scene_wallpaper_pause(handler, value),
                "theme": lambda value: value is None,
            })
            scene = Scene("rollback-pause", "Rollback", (
                SceneStep("wallpaper_pause", "true"),
                SceneStep("theme", "dark"),
            ))
            self.assertFalse(executor.apply(scene))
            self.assertEqual(calls, ["pause", "play"])
            self.assertFalse(settings.get("wallpaper_paused"))
            self.assertFalse(executor.rollback_errors)

    def test_trigger_engine_replaces_scene_trigger_set(self):
        engine = TriggerEngine()
        engine.replace([
            Trigger("scene:time:22:00", "time", "22:00", "scene"),
        ])
        self.assertEqual(
            engine.matching("time", "22:00")[0].scene_id, "scene",
        )
        with self.assertRaises(ValueError):
            engine.replace([
                Trigger("same", "time", "20:00", "first"),
                Trigger("same", "time", "21:00", "second"),
            ])
        with self.assertRaises(ValueError):
            validate_scene({
                "id": "duplicate-triggers",
                "name": "Duplicate triggers",
                "steps": [{"action": "theme", "value": "dark"}],
                "triggers": [
                    {"kind": "time", "value": "20:00"},
                    {"kind": "time", "value": "20:00"},
                ],
            })

    def test_scene_validation_rejects_unhashable_enum_values(self):
        with self.assertRaises(ValueError):
            validate_scene({
                "id": "bad-tool-action",
                "name": "Bad tool action",
                "steps": [{
                    "action": "tool",
                    "value": {"id": "rainmeter", "action": []},
                }],
            })
        with self.assertRaises(ValueError):
            validate_scene({
                "id": "bad-trigger-kind",
                "name": "Bad trigger kind",
                "steps": [{"action": "theme", "value": "dark"}],
                "triggers": [{"kind": [], "value": "connected"}],
            })


class IslandProfileTests(unittest.TestCase):
    def test_profile_save_apply_export_import_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = SettingsStore(root / "settings.json")
            settings.set("island_edge", "left")
            settings.set("island_scale", 125)
            settings.save()
            store = IslandProfileStore(root / "profiles")
            profile_id = store.save_current(settings, "Left side", "left-side")
            profile = store.get(profile_id)
            self.assertEqual(set(profile["settings"]), set(PROFILE_KEYS))

            settings.set("island_edge", "right")
            settings.set("island_scale", 100)
            settings.save()
            self.assertTrue(store.apply(profile_id, settings))
            self.assertEqual(settings.get("island_edge"), "left")
            self.assertEqual(settings.get("island_scale"), 125)

            export_path = store.export_file(profile_id, root / "export.json")
            imported = store.import_file(export_path)
            self.assertNotEqual(imported["id"], profile_id)
            self.assertEqual(imported["settings"], profile["settings"])
            self.assertTrue(store.delete(imported["id"]))

    def test_profile_count_cap_and_unknown_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = IslandProfileStore(root / "profiles")
            store.directory.mkdir()
            for index in range(PROFILE_MAX_FILES):
                (store.directory / f"existing-{index}.json").write_text(
                    "{}", encoding="utf-8",
                )
            settings = SettingsStore(root / "settings.json")
            with self.assertRaises(ValueError):
                store.save(settings, "At limit", "at-limit")
            with self.assertRaises(ValueError):
                store.import_file(self._write_invalid(root))

    def test_profile_import_rejects_unhashable_enum_values(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = SettingsStore(root / "settings.json")
            store = IslandProfileStore(root / "profiles")
            profile_id = store.save(settings, "Valid", "valid")
            path = root / "malformed.json"
            profile = store.get(profile_id)
            profile["settings"]["island_edge"] = []
            path.write_text(
                json.dumps(profile), encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                store.import_file(path)

    def test_profile_save_enforces_serialized_file_size_cap(self):
        values = dict(DEFAULTS)
        values["island_hide_apps"] = ['"' * 260 for _ in range(128)]

        class SettingsSnapshot:
            def get(self, key):
                return values[key]

        with tempfile.TemporaryDirectory() as directory:
            store = IslandProfileStore(Path(directory) / "profiles")
            with self.assertRaisesRegex(ValueError, "larger than 64 KB"):
                store.save(SettingsSnapshot(), "Oversized", "oversized")
            self.assertIsNone(store.get("oversized"))

    def test_profile_store_does_not_load_files_past_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            store = IslandProfileStore(Path(directory) / "profiles")
            settings = SettingsStore(Path(directory) / "settings.json")
            store.save(settings, "Last", "z-last")
            for index in range(PROFILE_MAX_FILES):
                (store.directory / f"a-{index:02}.json").write_text(
                    "{}", encoding="utf-8",
                )
            self.assertIsNone(store.get("z-last"))

    @staticmethod
    def _write_invalid(root: Path) -> Path:
        path = root / "invalid.json"
        path.write_text(
            '{"schema":1,"id":"bad","name":"Bad","settings":{},"extra":1}',
            encoding="utf-8",
        )
        return path


class StudioCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = Path(__file__).resolve().parents[1]

    def test_command_dispatch_validates_files_unknown_ids_and_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scenes = SceneStore(root / "scenes")
            looks = LookLibrary(
                self.root / "padstudio" / "data" / "looks",
                root / "custom-looks",
            )

            class Profiles:
                def get(self, profile_id):
                    return {"id": profile_id} if profile_id == "known" else None

            calls = []
            dispatcher = StudioCommandDispatcher(
                scenes, looks, Profiles(),
                lambda *args: calls.append(args) or True,
            )
            self.assertFalse(dispatcher.dispatch({
                "command": "scene", "id": "not-a-scene",
            })["ok"])
            self.assertFalse(dispatcher.dispatch({
                "command": "look", "id": "not-a-look",
            })["ok"])
            self.assertFalse(dispatcher.dispatch({
                "command": "profile", "id": "not-a-profile",
            })["ok"])
            self.assertFalse(dispatcher.dispatch({
                "command": "mystery",
            })["ok"])
            self.assertFalse(calls)

            scenes.save(Scene(
                "known-scene", "Known", (SceneStep("theme", "dark"),),
            ))
            self.assertTrue(dispatcher.dispatch({
                "command": "scene", "id": "known-scene",
            })["ok"])
            self.assertEqual(calls, [("scene", "known-scene", None)])

    def test_local_server_uses_user_name_and_accepts_fake_client_request(self):
        username = f"m39-test-{os.getpid()}"
        self.assertEqual(studio_server_name(username), f"padstudio-{username}")

        class FakeDispatcher:
            def dispatch(self, command):
                if command == {"command": "state"}:
                    return {"ok": True, "state": "ready"}
                return {"ok": False, "error": "unknown"}

        server = StudioCommandServer(FakeDispatcher(), username)
        self.assertTrue(server.listen(), server.server.errorString())
        response_box = []
        loop = QEventLoop()

        def send() -> None:
            response_box.append(
                send_studio_command({"command": "state"}, username, 1000)
            )
            loop.quit()

        try:
            QTimer.singleShot(0, send)
            QTimer.singleShot(2000, loop.quit)
            loop.exec()
        finally:
            server.close()
            server.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
        self.assertEqual(response_box, [{"ok": True, "state": "ready"}])


class BackgroundAndSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_background_exit_monitor_waits_sixty_seconds_and_resets(self):
        monitor = BackgroundExitMonitor()
        self.assertFalse(monitor.update(False, 100.0))
        self.assertFalse(monitor.update(False, 159.9))
        self.assertTrue(monitor.update(False, 160.0))
        self.assertFalse(monitor.update(True, 161.0))
        self.assertFalse(monitor.update(False, 200.0))

    def test_background_mode_shows_and_reuses_the_tray_icon(self):
        class FakeAction:
            class Signal:
                def connect(self, _callback):
                    pass

            triggered = Signal()

        class FakeMenu:
            def __init__(self):
                self.actions = []

            def addAction(self, _label):
                action = FakeAction()
                self.actions.append(action)
                return action

            def addSeparator(self):
                pass

        class FakeTray:
            def __init__(self, _parent):
                self.show_count = 0
                self.context_menu = None

            def setIcon(self, _icon):
                pass

            def setContextMenu(self, menu):
                self.context_menu = menu

            def setToolTip(self, _tooltip):
                pass

            def show(self):
                self.show_count += 1

        class FakeWorker:
            class Signal:
                def connect(self, _callback):
                    pass

            result = Signal()

            def __init__(self, _client):
                pass

        window = StudioWindow.__new__(StudioWindow)
        QMainWindow.__init__(window)
        window.tray = None
        window.theme_manager = type(
            "ThemeManager", (), {
                "theme": type(
                    "Theme", (), {
                        "colors": {"muted": "#808080", "accent": "#ffffff"},
                    },
                )(),
            },
        )()
        window.background_timer = type(
            "Timer", (), {"start": lambda _self: None},
        )()
        window.desk_timer = type(
            "Timer", (), {"start": lambda _self, _interval: None},
        )()
        window._background_worker = None
        window.ipc = object()
        application = QApplication.instance()
        quit_on_last_window = application.quitOnLastWindowClosed()
        try:
            with (
                patch("padstudio.ui.studio.QSystemTrayIcon", FakeTray),
                patch("padstudio.ui.studio.QMenu", FakeMenu),
                patch("padstudio.ui.studio.make_icon", return_value=object()),
                patch("padstudio.ui.studio.IpcWorker", FakeWorker),
            ):
                window.start_background()
                window.start_background()
            self.assertEqual(window.tray.show_count, 2)
            self.assertEqual(len(window.tray.context_menu.actions), 2)
        finally:
            application.setQuitOnLastWindowClosed(quit_on_last_window)
            window.deleteLater()
            application.processEvents()

    def test_settings_page_shows_only_current_and_explicitly_future_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            page = SettingsPage(
                settings, lambda _settings: "off",
                lambda _status: None, lambda _enabled: None,
            )
            titles = [
                page.tabs.tabText(index)
                for index in range(page.tabs.count())
            ]
            self.assertEqual(titles, [
                "General", "Behaviour", "Shortcuts", "Taskbar",
                "Privacy", "Performance", "Diagnostics", "About",
            ])
            self.assertFalse(page.tabs.isTabEnabled(2))
            self.assertIn("M41", page.tabs.tabToolTip(2))
            self.assertFalse(page.tabs.isTabEnabled(3))
            self.assertIn("M49", page.tabs.tabToolTip(3))
            self.assertNotIn("island_position", page.controls)
            edge = page.controls["island_edge"]
            edge.setCurrentIndex(edge.findData("left"))
            self.assertEqual(settings.get("island_edge"), "left")
            alignment = page.controls["island_align"]
            alignment.setCurrentIndex(alignment.findData("end"))
            self.assertEqual(settings.get("island_align"), "end")
            page.close()

    def test_update_check_runs_outside_the_gui_thread(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            page = SettingsPage(
                settings,
                lambda _settings: threading.current_thread().name,
                lambda _status: None,
                lambda _enabled: None,
            )
            loop = QEventLoop()
            page._update_bridge.finished.connect(lambda _status: loop.quit())
            QTimer.singleShot(2000, loop.quit)
            page.check_update_button.click()
            loop.exec()
            self.assertEqual(page.update_status.text(), "padstudio-update-check")
            self.assertTrue(page.check_update_button.isEnabled())
            page.close()

    def test_ipc_worker_keeps_command_type_when_loopback_is_unavailable(self):
        class UnavailableClient:
            def request(self, _message, timeout):
                raise OSError("offline")

        worker = IpcWorker(UnavailableClient())
        loop = QEventLoop()
        responses = []
        worker.result.connect(lambda result: (responses.append(result), loop.quit()))
        QTimer.singleShot(2000, loop.quit)
        worker.request({"t": "studio_poll"})
        loop.exec()
        worker.stop()
        self.assertEqual(responses, [{
            "ok": False, "t": "studio_poll", "error": "IPC unavailable",
        }])


if __name__ == "__main__":
    unittest.main()
