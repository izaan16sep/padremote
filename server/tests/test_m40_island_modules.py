from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from padstudio.core.island_profiles import IslandProfileStore, PROFILE_KEYS
from padstudio.core.scenes import Scene, SceneStep, SceneStore
from padstudio.core.settings import SettingsStore, migrate_settings
from padstudio.core.studio_commands import StudioCommandDispatcher
from padstudio.core.studio_server import StudioCommandServer
from padstudio.core.theme.library import LookLibrary
from padstudio.ui.island.modules import ScenesModule
from padstudio.ui.island.state import (
    DEFAULT_MODULES, MODULES, winning_glance,
)
from padstudio.ui.metrics import (
    ISLAND_PAGE_HEIGHTS, ISLAND_SCENES_COMMAND_TIMEOUT_MS,
    ISLAND_SCENES_STATE_POLL_MS,
)
from padstudio.ui.services.studio_command_client import StudioCommandClient
from padstudio.ui.strings import text


def _process_until(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    QApplication.processEvents()
    return bool(predicate())


class FakeClient:
    def __init__(self, auto=None):
        self.commands: list[dict] = []
        self.callbacks: list = []
        self.auto = auto
        self.cancelled = 0

    def request(self, command, callback, **_kwargs):
        self.commands.append(dict(command))
        self.callbacks.append(callback)
        if self.auto is not None:
            response = self.auto(command)
            if response is not None:
                callback(response)

    def complete(self, response, index=-1):
        if self.callbacks:
            self.callbacks[index](response)

    def cancel_all(self):
        self.cancelled += 1


def _state_response(*, dark=False, scenes=None, volume=62):
    state = {
        "scenes": scenes if scenes is not None else [
            {"id": "work", "name": "Work", "icon": "clapperboard"},
            {"id": "night", "name": "Night", "icon": "clapperboard"},
        ],
        "toggles": {
            "dark_mode": dark,
            "desktop_icons": True,
            "taskbar_autohide": False,
            "wallpaper_paused": False,
            "mute": False,
            "island_visible": True,
        },
        "volume": volume,
    }
    return {"ok": True, "msg": "Ready.", "state": state, **state}


class M40SettingsPriorityTests(unittest.TestCase):
    def test_scenes_is_appended_off_by_default_and_priority_migrates(self):
        self.assertEqual(MODULES[-1], "scenes")
        self.assertEqual(
            DEFAULT_MODULES, ("phone", "now", "system"),
        )
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            self.assertEqual(settings.get("island_priority_mode"), "auto")
            self.assertEqual(
                settings.get("island_modules"), ["phone", "now", "system"],
            )
            self.assertEqual(
                migrate_settings({"island_priority_mode": "order"})[
                    "island_priority_mode"
                ],
                "order",
            )
            self.assertEqual(
                migrate_settings({"island_priority_mode": "bad"})[
                    "island_priority_mode"
                ],
                "auto",
            )
            profiles = IslandProfileStore(Path(directory) / "profiles")
            profile_id = profiles.save_current(settings, "Auto")
            self.assertIn("island_priority_mode", PROFILE_KEYS)
            self.assertEqual(
                profiles.get(profile_id)["settings"]["island_priority_mode"],
                "auto",
            )
            legacy = profiles.get(profile_id)
            legacy["settings"].pop("island_priority_mode")
            legacy_path = Path(directory) / "profiles" / "legacy.json"
            legacy["id"] = "legacy"
            legacy_path.write_text(json.dumps(legacy), encoding="utf-8")
            self.assertEqual(
                profiles.get("legacy")["settings"]["island_priority_mode"],
                "auto",
            )

    def test_priority_modes_choose_expected_glance_with_all_modules(self):
        priorities = {module: 0 for module in MODULES}
        priorities.update({"timers": 70, "phone": 5})
        self.assertEqual(
            winning_glance(MODULES, priorities, "auto"), "timers",
        )
        self.assertEqual(
            winning_glance(MODULES, priorities, "order"), "phone",
        )
        without_phone = {
            module: priority for module, priority in priorities.items()
            if module != "phone"
        }
        self.assertEqual(
            winning_glance(MODULES, without_phone, "order"), "now",
        )
        self.assertEqual(
            winning_glance(MODULES, {}, "order"), None,
        )


class M40CommandChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = Path(__file__).resolve().parents[1]

    def _dispatcher(self, calls, scenes=None):
        looks = LookLibrary(
            self.root / "padstudio" / "data" / "looks",
            Path(tempfile.gettempdir()) / "m40-no-looks",
        )
        class Profiles:
            def get(self, profile_id):
                return {"id": profile_id} if profile_id == "known" else None
        store = scenes
        return StudioCommandDispatcher(
            store, looks, Profiles(),
            lambda *args: calls.append(args) or True,
        )

    def test_k10_dispatch_validates_ids_steps_and_maps_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            scenes = SceneStore(Path(directory) / "scenes")
            scenes.save(Scene("known", "Known", (SceneStep("theme", "dark"),)))
            calls: list[tuple] = []
            dispatcher = self._dispatcher(calls, scenes)
            for message in (
                {"c": "mystery"},
                {"c": "toggle", "id": "not_a_toggle", "v": 1},
                {"c": "toggle", "id": "mute", "v": 2},
                {"c": "toggle", "id": "mute"},
                {"c": "volume", "step": 3},
                {"c": "volume", "step": True},
                {"c": "scene", "id": "missing"},
                {"c": "state", "extra": 1},
            ):
                self.assertFalse(dispatcher.dispatch(message)["ok"], message)
            self.assertFalse(calls)

            self.assertTrue(dispatcher.dispatch({"c": "scene", "id": "known"})["ok"])
            for toggle in (
                "dark_mode", "desktop_icons", "taskbar_autohide",
                "wallpaper_paused", "mute", "island_visible",
            ):
                response = dispatcher.dispatch({
                    "c": "toggle", "id": toggle, "v": 1,
                })
                self.assertTrue(response["ok"], response)
                self.assertIn("msg", response)
            self.assertTrue(dispatcher.dispatch({
                "c": "volume", "step": -5,
            })["ok"])
            self.assertTrue(dispatcher.dispatch({
                "c": "volume", "step": 5,
            })["ok"])
            self.assertTrue(dispatcher.dispatch({"c": "state"})["ok"])
            self.assertTrue(dispatcher.dispatch({
                "c": "raise", "page": "looks",
            })["ok"])
            self.assertEqual(calls[0], ("scene", "known", None))
            self.assertEqual(calls[1], ("toggle", "dark_mode", True))
            self.assertEqual(calls[-4], ("volume", None, -5))
            self.assertEqual(calls[-3], ("volume", None, 5))
            self.assertEqual(calls[-2], ("state", None, None))
            self.assertEqual(calls[-1], ("raise", "looks", None))

            # Existing M39 callers keep working.
            self.assertTrue(dispatcher.dispatch({
                "command": "toggle", "id": "island", "value": True,
            })["ok"])
            self.assertEqual(calls[-1], ("toggle", "island", True))

    def test_k10_round_trip_through_real_local_server(self):
        username = f"m40-test-{os.getpid()}"
        received = []

        class FakeDispatcher:
            def dispatch(self, command):
                received.append(command)
                if command.get("c") == "state":
                    return {"ok": True, "msg": "Ready.", "state": {"ok": True}}
                if command.get("c") == "toggle":
                    return {"ok": True, "msg": "Done."}
                return {"ok": False, "msg": "Unknown command."}

        server = StudioCommandServer(FakeDispatcher(), username)
        self.assertTrue(server.listen(), server.server.errorString())
        client = StudioCommandClient(username)
        responses = []
        try:
            client.request({"c": "toggle", "id": "dark_mode", "v": 1},
                           responses.append)
            self.assertTrue(_process_until(lambda: bool(responses)))
            self.assertEqual(responses[0], {"ok": True, "msg": "Done."})
            self.assertEqual(
                received[-1], {"c": "toggle", "id": "dark_mode", "v": 1},
            )
        finally:
            client.cancel_all()
            server.close()
            server.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()

    def test_async_client_reports_timeout_for_silent_server(self):
        from PySide6.QtNetwork import QLocalServer
        from padstudio.core.studio_server import studio_server_name

        username = f"m40-silent-{os.getpid()}"
        server = QLocalServer()
        self.assertTrue(server.listen(studio_server_name(username)))
        sockets = []
        server.newConnection.connect(
            lambda: sockets.append(server.nextPendingConnection())
        )
        client = StudioCommandClient(username)
        responses = []
        try:
            client.request({"c": "state"}, responses.append, timeout_ms=60)
            self.assertTrue(_process_until(lambda: bool(responses), 1.0))
            self.assertTrue(responses[0].get("timeout"))
        finally:
            client.cancel_all()
            for socket in sockets:
                socket.abort()
            server.close()
            self.app.processEvents()

    def test_studio_mapping_for_toggles_volume_and_state(self):
        from padstudio.ui.studio import StudioWindow

        calls = []

        class FakeStudio:
            _execute_studio_command = StudioWindow._execute_studio_command
            _studio_command_state = StudioWindow._studio_command_state
            _read_native_bool = StudioWindow._read_native_bool
            _read_native_dark_mode = StudioWindow._read_native_dark_mode
            _studio_audio_backend = StudioWindow._studio_audio_backend
            _studio_audio_sample = StudioWindow._studio_audio_sample
            _studio_volume_step = StudioWindow._studio_volume_step

            def __init__(self):
                self.settings = SimpleNamespace(
                    data={},
                    get=lambda key: {
                        "island_enabled": True,
                        "wallpaper_paused": True,
                        "look_id": "midnight",
                    }.get(key),
                    set=lambda key, value: self.settings.data.__setitem__(key, value),
                    save=lambda: None,
                )
                self.scene_store = SimpleNamespace(list=lambda: [
                    SimpleNamespace(
                        id="work", name="Work", icon="clapperboard",
                        summary="Light.",
                    ),
                ])
                self.profile_store = SimpleNamespace(list=lambda: [])
                self.native_settings_ready = True
                self.native_settings = SimpleNamespace(
                    read=lambda key: {
                        "theme": {"AppsUseLightTheme": 0},
                        "desktop_icons": False,
                        "taskbar": True,
                    }[key]
                )
                self.phone_worker = SimpleNamespace(
                    requests=[],
                    request=lambda message: self.phone_worker.requests.append(message),
                )
                self._audio_backend = SimpleNamespace(
                    volume=60,
                    set_volume=lambda value: (
                        setattr(self._audio_backend, "volume", value) or True
                    ),
                    read_volume_sample=lambda: (self._audio_backend.volume, True),
                )
                self.isVisible = lambda: True
                self.shell = SimpleNamespace(
                    router=SimpleNamespace(page_ids=("looks", "island")),
                    navigate=lambda page: calls.append(("page", page)),
                )

            def _scene_theme(self, value):
                calls.append(("theme", value))
                return True

            def _scene_desktop_icons(self, value):
                calls.append(("icons", value))
                return True

            def _scene_taskbar(self, value):
                calls.append(("taskbar", value))
                return True

            def _scene_wallpaper_pause(self, value):
                calls.append(("wallpaper", value))
                return True

            def _show_studio(self):
                calls.append(("show",))

        studio = FakeStudio()
        self.assertTrue(studio._execute_studio_command("toggle", "dark_mode", True))
        self.assertTrue(studio._execute_studio_command("toggle", "desktop_icons", False))
        self.assertTrue(studio._execute_studio_command("toggle", "taskbar_autohide", True))
        self.assertTrue(studio._execute_studio_command("toggle", "wallpaper_paused", False))
        self.assertTrue(studio._execute_studio_command("toggle", "mute", True))
        self.assertTrue(studio._execute_studio_command("toggle", "island_visible", True))
        self.assertEqual(calls[:4], [
            ("theme", "dark"), ("icons", "false"),
            ("taskbar", "false"), ("wallpaper", "false"),
        ])
        self.assertEqual(studio.phone_worker.requests[-1], {
            "t": "media", "a": "mute", "v": True,
        })
        response = studio._execute_studio_command("volume", None, -5)
        self.assertTrue(response["ok"])
        self.assertEqual(response["volume"], 55)
        self.assertEqual(studio._audio_backend.volume, 55)
        state = studio._studio_command_state()
        self.assertEqual(state["state"]["volume"], 55)
        self.assertEqual(state["state"]["scene_ids"], ["work"])
        self.assertEqual(state["state"]["toggles"], {
            "dark_mode": True,
            "desktop_icons": False,
            "taskbar_autohide": False,
            "wallpaper_paused": True,
            "mute": True,
            "island_visible": True,
        })


class M40ScenesModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_state_refreshes_at_one_hz_only_while_visible(self):
        client = FakeClient()
        module = ScenesModule(client=client)
        module.show()
        self.app.processEvents()
        self.assertEqual(client.commands, [{"c": "state"}])
        self.assertEqual(module.state_timer.interval(), ISLAND_SCENES_STATE_POLL_MS)
        self.assertEqual(ISLAND_SCENES_STATE_POLL_MS, 1000)
        self.assertTrue(module.state_timer.isActive())
        module.state_timer.timeout.emit()
        self.assertEqual(len(client.commands), 1)
        client.complete(_state_response())
        self.app.processEvents()
        self.assertTrue(module._online)
        self.assertFalse(module.state_timer.isActive() is False)
        module.state_timer.timeout.emit()
        self.assertEqual(len(client.commands), 2)
        client.complete(_state_response())
        module.hide()
        self.app.processEvents()
        self.assertFalse(module.state_timer.isActive())
        module._poll_state()
        module.state_timer.timeout.emit()
        self.assertEqual(len(client.commands), 2)
        module.show()
        self.app.processEvents()
        self.assertEqual(len(client.commands), 3)
        module.stop()

    def test_studio_not_running_empty_state_and_open_background_action(self):
        client = FakeClient(auto=lambda _command: {
            "ok": False,
            "error": "Studio isn't running.",
            "unavailable": True,
        })
        module = ScenesModule(client=client)
        opened = []
        module.open_studio_requested.connect(lambda: opened.append(True))
        module.show()
        self.app.processEvents()
        self.assertTrue(module.off_state.isVisible())
        self.assertTrue(module.content.isHidden())
        self.assertEqual(module.off_state.accessibleName(), text("island_scenes_off_title"))
        self.assertEqual(module.off_state.accessibleName(), "Studio isn’t running")
        self.assertEqual(
            module.open_studio_button.text(), "Open Studio in the background",
        )
        module.open_studio_button.click()
        self.assertEqual(opened, [True])
        module.stop()

    def test_scenes_to_k10_mappings_with_fake_server(self):
        username = f"m40-scenes-{os.getpid()}"
        toggles = {
            "dark_mode": False, "desktop_icons": True,
            "taskbar_autohide": False, "wallpaper_paused": False,
            "mute": False, "island_visible": True,
        }
        state = {"volume": 62}
        received = []

        class Dispatcher:
            def dispatch(self, message):
                received.append(message)
                kind = message.get("c")
                if kind == "state":
                    payload = {
                        "scenes": [
                            {"id": "work", "name": "Work", "icon": "clapperboard"},
                            {"id": "night", "name": "Night", "icon": "clapperboard"},
                        ],
                        "toggles": dict(toggles),
                        "volume": state["volume"],
                    }
                    return {"ok": True, "msg": "Ready.", "state": payload}
                if kind == "toggle":
                    toggles[message["id"]] = bool(message["v"])
                    return {"ok": True, "msg": "Done."}
                if kind == "volume":
                    state["volume"] = max(
                        0, min(100, state["volume"] + message["step"])
                    )
                    return {"ok": True, "msg": "Done.", "volume": state["volume"]}
                if kind == "scene":
                    return {"ok": True, "msg": "Applied."}
                return {"ok": False, "msg": "Unknown command."}

        server = StudioCommandServer(Dispatcher(), username)
        self.assertTrue(server.listen(), server.server.errorString())
        client = StudioCommandClient(username)
        module = ScenesModule(client=client, command_timeout_ms=500)
        try:
            module.show()
            self.assertTrue(_process_until(lambda: module._online is True))
            self.assertTrue(module.scene_buttons["work"].isVisible())
            module.scene_buttons["work"].click()
            self.assertTrue(_process_until(
                lambda: not module._pending and received[-1].get("c") == "scene"
            ))
            self.assertEqual(received[-1], {"c": "scene", "id": "work"})

            expected = [
                ("dark_mode", 1), ("desktop_icons", 0),
                ("taskbar_autohide", 1), ("wallpaper_paused", 1),
                ("mute", 1),
            ]
            for key, value in expected:
                module.toggles[key].click()
                self.assertTrue(_process_until(
                    lambda key=key: not module._pending
                    and received[-1].get("c") == "toggle"
                    and received[-1].get("id") == key
                ))
                self.assertEqual(
                    received[-1],
                    {"c": "toggle", "id": key, "v": value},
                )
            self.assertTrue(_process_until(
                lambda: module.toggles["wallpaper_paused"].text()
                == "Play wallpaper"
            ))
            self.assertTrue(_process_until(
                lambda: module.toggles["mute"].text() == "Unmute"
            ))
            module.volume_down.click()
            self.assertTrue(_process_until(
                lambda: not module._pending
                and received[-1] == {"c": "volume", "step": -5}
            ))
            module.volume_up.click()
            self.assertTrue(_process_until(
                lambda: not module._pending
                and received[-1] == {"c": "volume", "step": 5}
            ))
            self.assertTrue(_process_until(lambda: module._volume == 62))
            self.assertFalse(module.error_label.isVisible())
        finally:
            module.stop()
            server.close()
            server.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()

    def test_toggle_spinner_timeout_and_plain_error(self):
        client = FakeClient()
        module = ScenesModule(client=client, command_timeout_ms=30)
        module.show()
        self.app.processEvents()
        client.complete(_state_response())
        self.app.processEvents()
        self.assertTrue(module._online)
        self.assertEqual(ISLAND_SCENES_COMMAND_TIMEOUT_MS, 3000)
        module.toggles["dark_mode"].click()
        self.assertTrue(module.toggles["dark_mode"].busy)
        self.assertTrue(module.spinner_timer.isActive())
        self.assertEqual(
            client.commands[-1], {"c": "toggle", "id": "dark_mode", "v": 1},
        )
        self.assertTrue(_process_until(
            lambda: not module.toggles["dark_mode"].busy, 1.0,
        ))
        self.assertFalse(module.spinner_timer.isActive())
        self.assertTrue(module.error_label.isVisible())
        self.assertIn("Studio didn't reply in time", module.error_label.text())
        self.assertIn("Dark mode", module.error_label.text())
        self.assertFalse(module.toggles["dark_mode"].isChecked())
        module.stop()

    def test_toggle_server_error_reverts_state_and_shows_message(self):
        client = FakeClient()
        module = ScenesModule(client=client)
        module.show()
        self.app.processEvents()
        client.complete(_state_response())
        self.app.processEvents()
        button = module.toggles["desktop_icons"]
        self.assertTrue(button.isChecked())
        button.click()
        self.assertFalse(button.isChecked())
        client.complete({"ok": False, "msg": "Desktop icons could not be changed."})
        self.app.processEvents()
        self.assertTrue(button.isChecked())
        self.assertFalse(button.busy)
        self.assertIn("Desktop icons could not be changed.", module.error_label.text())
        module.stop()

    def test_open_studio_background_uses_background_flag(self):
        from padstudio.ui.island.window import IslandWindow

        started = []
        fake = SimpleNamespace(launch_worker=SimpleNamespace(start=started.append))
        IslandWindow._open_studio_background(fake)
        argv = started[-1]
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(argv[-4:], ["-m", "padstudio", "--studio", "--background"])
        self.assertEqual(ISLAND_PAGE_HEIGHTS["scenes"], 204)


class M40IslandIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_island_page_priority_control_and_all_modules_coexist(self):
        from padstudio.review.checks import active_fast_timers
        from padstudio.ui.theme_manager import ThemeManager
        from padstudio.ui.pages.island import IslandPage
        from padstudio.ui.island.window import IslandWindow

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = SettingsStore(root / "settings.json")
            settings.set(
                "island_modules",
                ["timers", *[m for m in MODULES if m != "timers"]],
            )
            settings.set("ui_reduce_motion", "on")
            settings.save()
            library = LookLibrary(
                Path(__file__).resolve().parents[1] / "padstudio" / "data" / "looks",
                root / "looks",
            )
            manager = ThemeManager(library)
            manager.apply("midnight")
            default_settings = SettingsStore(root / "default-settings.json")
            default_page = IslandPage(default_settings, manager)
            self.assertFalse(
                default_page.module_cards["scenes"].toggle.isChecked()
            )
            self.assertEqual(default_page.priority.buttons[0].text(), "Auto")
            self.assertEqual(default_page.priority.buttons[1].text(), "Order")
            default_page.close()
            page = IslandPage(settings, manager)
            self.assertEqual(page.priority_row.accessibleName(), "Compact pill shows")
            self.assertEqual(page.priority.accessibleName(), "Segmented control")
            self.assertEqual(set(page.module_cards), set(MODULES))
            self.assertTrue(page.module_cards["scenes"].toggle.isChecked())
            page.priority.buttons[1].click()
            self.assertEqual(settings.get("island_priority_mode"), "order")
            self.assertEqual(
                page.preview_stage.island_view._priority_mode, "order",
            )
            page.close()

            client = FakeClient(auto=lambda command: (
                _state_response() if command.get("c") == "state" else {"ok": True}
            ))
            with (
                patch("padstudio.ui.island.window.server_config.SETTINGS_PATH", settings.path),
                patch("padstudio.ui.island.window.server_config.ISLAND_NOTES_PATH", root / "notes.json"),
                patch("padstudio.ui.island.window.server_config.ISLAND_SHELF_PATH", root / "shelf.json"),
                patch("padstudio.ui.island.window.server_config.APPS_PATH", root / "apps.json"),
                patch("padstudio.ui.island.window.server_config.STUDIO_TOKEN_PATH", root / "studio.token"),
            ):
                window = IslandWindow(
                    settings=settings,
                    style_applier=lambda _window: False,
                    apps_loader=lambda: {},
                    studio_command_client=client,
                )
                try:
                    self.assertEqual(set(window.view.modules), set(MODULES))
                    self.assertIn("scenes", window.view.tab_buttons)
                    self.assertEqual(
                        window.view.tab_buttons["scenes"].accessibleName(),
                        "Scenes",
                    )
                    window.show()
                    self.app.processEvents()
                    window.controller.click()
                    self.assertTrue(window.controller.select_tab("scenes"))
                    self.app.processEvents()
                    self.assertTrue(window.scenes_module.isVisible())
                    self.assertTrue(window.scenes_module.state_timer.isActive())
                    self.assertEqual(
                        window.scenes_module.state_timer.interval(), 1000,
                    )
                    self.assertEqual(active_fast_timers(window), [])
                    window.controller.escape()
                    self.app.processEvents()
                    self.assertFalse(window.scenes_module.state_timer.isActive())
                    self.assertEqual(active_fast_timers(window), [])
                    window.view.set_priority_mode("order")
                    window.view.refresh_glance()
                    self.assertEqual(window.view.glance_label.text(), "Timers")
                    window.view.set_priority_mode("auto")
                    window.view.refresh_glance()
                    self.assertNotEqual(window.view.glance_label.text(), "Timers")
                finally:
                    window.close()
                    self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
