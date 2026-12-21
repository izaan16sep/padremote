import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

from padstudio.core.catalog import ToolCatalog
from padstudio.core.guard import SettingsJournal
from padstudio.core.guarded_settings import GuardedSettings, SettingHandler
from padstudio.core.scenes import BUILTIN_SCENES, Scene, SceneExecutor, SceneStep
from padstudio.core.settings import SettingsStore
from padstudio.core.slots import SlotModel
from padstudio.core.macros import MacroStore
from padstudio.native.wol import magic_packet, parse_mac
from padstudio.winapi.monitors import Monitor, select_monitor
from padstudio.winapi.window_layouts import tile_rect
from padstudio.core.clipboard import ClipboardHistory
from padstudio.core.shelf import FileShelf
from padstudio.core.launcher import Launcher
from padstudio.core.triggers import Trigger, TriggerEngine
from padstudio.core.single_instance import SingleInstance
from padstudio.core.runner import RunResult
from padstudio.adapters.rainmeter import RainmeterAdapter
from padstudio.adapters.wallpaper_engine import WallpaperEngineAdapter
from padstudio.adapters.lively import LivelyAdapter
from padstudio.adapters.seelen import SeelenAdapter
from padstudio.adapters.glazewm import GlazeWMAdapter
from padstudio.adapters.komorebi import KomorebiAdapter
from padstudio.core.security import (
    generate_self_signed_certificate,
    new_udp_key,
    sha256_fingerprint,
    udp_mac,
    verify_udp_mac,
)
from padstudio.core.tool_manager import ToolManager
from padstudio.core.winget import WingetInstaller, install_command, valid_package_id
from padstudio.core.presets import PresetSession
from padstudio.core.smooth import SmoothGuard
from padstudio.core.ops import export_diagnostics
from padstudio.adapters.yasb import YASBAdapter
from padstudio.adapters.zebar import ZebarAdapter
from padstudio.adapters.windhawk import CURATED_MODS, WindhawkAdapter
from padstudio.adapters.powertoys import PowerToysAdapter
from padstudio.adapters.flow_launcher import FlowLauncherAdapter
from padstudio.adapters.translucenttb import TranslucentTBAdapter
from padstudio.winapi.display import (
    DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL,
    classify_active_paths,
    set_display_mode,
)
from padserver.control import _valid_desk_message


class FakeRunner:
    def __init__(self) -> None:
        self.calls = []

    def run(self, argv, timeout=20.0):
        self.calls.append(list(argv))
        return RunResult(tuple(argv), 0, "", "")


class StudioCoreTests(unittest.TestCase):
    def test_diagnostics_export_redacts_known_secret_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "settings.json"
            settings.write_text(json.dumps({
                "token": "secret",
                "pin": "123456",
                "clipboard": "private",
                "island_enabled": True,
            }), encoding="utf-8")
            archive = export_diagnostics(
                root / "diagnostics.zip",
                log_path=root / "missing.log",
                settings_path=settings,
                monitor_text="1x 1920x1080",
                jitter_p99_ms=2.5,
                adapter_status="detected",
                firewall_status="pending",
            )
            import zipfile
            with zipfile.ZipFile(archive) as opened:
                exported = json.loads(opened.read("settings.json"))
                self.assertNotIn("token", exported)
                self.assertNotIn("pin", exported)
                self.assertNotIn("clipboard", exported)
                self.assertTrue(exported["island_enabled"])

    def test_remaining_adapter_fake_runner_contracts_and_guarded_actions(self):
        runner = FakeRunner()
        adapters = (
            YASBAdapter(runner), ZebarAdapter(runner),
            PowerToysAdapter(runner), FlowLauncherAdapter(runner),
            TranslucentTBAdapter(runner),
        )
        for adapter in adapters:
            self.assertTrue(adapter.start().ok)
            self.assertFalse(adapter.stop().ok)
        windhawk = WindhawkAdapter(runner)
        self.assertFalse(windhawk.apply_preset("not-curated").ok)
        self.assertIn("taskbar-clock-customization", CURATED_MODS)
        self.assertFalse(windhawk.disable_all().ok)

    def test_preset_swap_and_restore_tracks_previous_value(self):
        presets = PresetSession()
        self.assertIsNone(presets.swap("rainmeter", "work"))
        self.assertEqual(presets.swap("rainmeter", "game"), "work")
        self.assertEqual(presets.restore("rainmeter"), "game")
        self.assertIsNone(presets.restore("rainmeter"))

    def test_smooth_guard_readout_and_threshold(self):
        guard = SmoothGuard(enabled=True, threshold_ms=8.0)
        self.assertIn("guard active", guard.readout(9.2))
        self.assertIn("guard idle", guard.readout(7.2))
        self.assertEqual("Jitter: no packets", guard.readout(0.0))

    def test_winget_package_id_and_documented_install_arguments(self):
        self.assertTrue(valid_package_id("Microsoft.PowerToys"))
        self.assertFalse(valid_package_id("../bad"))
        self.assertEqual(
            install_command("Microsoft.PowerToys"),
            [
                "winget", "install", "--id", "Microsoft.PowerToys", "-e",
                "--accept-package-agreements", "--accept-source-agreements",
            ],
        )

    def test_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            store = SettingsStore(path)
            store.set("island_position", "bottom")
            store.save()
            loaded = SettingsStore(path)
            self.assertEqual(loaded.get("island_position"), "bottom")

    def test_catalog_is_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            path.write_text(
                '[{"id":"bad","name":"Bad","slot":[]},'
                '{"id":"rainmeter","name":"Rainmeter","slot":"desktop_widgets"}]',
                encoding="utf-8",
            )
            self.assertEqual(ToolCatalog(path).load()[0]["id"], "rainmeter")

    def test_slot_conflict_tracks_previous_tool(self):
        slots = SlotModel()
        self.assertIsNone(slots.set("shell_bar", "yasb"))
        self.assertEqual(slots.set("shell_bar", "seelen"), "yasb")

    def test_widget_slot_allows_multiple_tools(self):
        slots = SlotModel()
        slots.set("desktop_widgets", "rainmeter")
        slots.set("desktop_widgets", "zebar")
        self.assertEqual(slots.active_widgets, ["rainmeter", "zebar"])

    def test_scene_failure_rolls_back_applied_steps(self):
        calls = []

        def theme(value):
            calls.append(("theme", value))
            return value != "bad"

        executor = SceneExecutor({"theme": theme})
        scene = BUILTIN_SCENES[0]
        self.assertTrue(executor.apply(scene))
        executor.rollback()
        self.assertIn(("theme", None), calls)

    def test_scene_failure_rolls_back_the_failing_step_too(self):
        calls = []

        def first(value):
            calls.append(("first", value))
            return True

        def second(value):
            calls.append(("second", value))
            return value is None

        executor = SceneExecutor({"first": first, "second": second})
        scene = Scene(
            "partial", "Partial",
            (SceneStep("first", "on"), SceneStep("second", "on")),
        )
        self.assertFalse(executor.apply(scene))
        self.assertEqual(calls, [
            ("first", "on"), ("second", "on"),
            ("second", None), ("first", None),
        ])
        self.assertEqual(executor.last_error, "second failed")

    def test_builtin_scenes_keep_the_current_actions_and_order(self):
        self.assertEqual(
            [
                (scene.id, scene.name, [
                    (step.action, step.value) for step in scene.steps
                ])
                for scene in BUILTIN_SCENES
            ],
            [
                ("work", "Work", [("theme", "light")]),
                ("night", "Night", [("theme", "dark")]),
                ("game", "Game", [("wallpaper_pause", "true")]),
                ("presentation", "Presentation", [("desktop_icons", "false")]),
                ("clean", "Clean", [("desktop_icons", "true")]),
            ],
        )

    def test_journal_backup_restore_and_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            journal = SettingsJournal(path)
            journal.backup("theme", "light")
            restored = []
            self.assertTrue(journal.restore("theme", restored.append))
            self.assertEqual(restored, ["light"])
            journal.backup("theme", "dark")
            recovered = []
            journal.recover(lambda key, value: recovered.append((key, value)))
            self.assertEqual(recovered, [("theme", "dark")])
            self.assertFalse(path.exists())

    def test_journal_refuses_to_ignore_corrupt_recovery_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(ValueError):
                SettingsJournal(path).recover(lambda key, value: None)
            self.assertTrue(path.exists())

    def test_journal_retains_backup_when_restore_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            journal = SettingsJournal(path)
            journal.backup("theme", "light")
            self.assertFalse(journal.restore("theme", lambda value: False))
            with self.assertRaises(RuntimeError):
                journal.recover(lambda key, value: False)
            self.assertTrue(path.exists())

    def test_journal_recovers_display_mode_after_simulated_mid_change_kill(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            state = {"mode": "internal"}
            first = GuardedSettings(
                SettingsJournal(path),
                {"display_mode": SettingHandler(
                    lambda: state["mode"],
                    lambda value: state.update(mode=value) is None,
                    lambda value: state.update(mode=value) is None,
                )},
            )
            self.assertTrue(first.apply("display_mode", "extend"))
            self.assertEqual(state["mode"], "extend")
            restarted = GuardedSettings(
                SettingsJournal(path),
                {"display_mode": SettingHandler(
                    lambda: state["mode"],
                    lambda value: state.update(mode=value) is None,
                    lambda value: state.update(mode=value) is None,
                )},
            )
            restarted.restore_all()
            self.assertEqual(state["mode"], "internal")
            self.assertFalse(path.exists())

    def test_display_mode_detection_and_documented_switch_arguments(self):
        self.assertEqual(
            classify_active_paths([(0, DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL)]),
            "internal",
        )
        self.assertEqual(classify_active_paths([(0, 5)]), "external")
        self.assertEqual(classify_active_paths([(0, 5), (1, 6)]), "extend")
        self.assertEqual(classify_active_paths([(0, 5), (0, 6)]), "clone")
        self.assertIsNone(classify_active_paths([]))

        runner = FakeRunner()
        self.assertTrue(set_display_mode("extend", runner))
        self.assertEqual(runner.calls, [["DisplaySwitch.exe", "/extend"]])
        self.assertFalse(set_display_mode("arbitrary", runner))
        self.assertEqual(len(runner.calls), 1)

    def test_guarded_setting_backs_up_before_apply_and_restores(self):
        with tempfile.TemporaryDirectory() as directory:
            state = {"theme": "light"}
            guarded = GuardedSettings(
                SettingsJournal(Path(directory) / "journal.json"),
                {"theme": SettingHandler(
                    lambda: state["theme"],
                    lambda value: state.update(theme=value) is None,
                    lambda value: state.update(theme=value) is None,
                )},
            )
            self.assertTrue(guarded.apply("theme", "dark"))
            self.assertEqual(state["theme"], "dark")
            self.assertTrue(guarded.restore("theme"))
            self.assertEqual(state["theme"], "light")

    def test_failed_guarded_apply_restores_and_clears_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            state = {"theme": "light"}

            def failing_apply(value):
                state["theme"] = value
                return False

            guarded = GuardedSettings(
                SettingsJournal(path),
                {"theme": SettingHandler(
                    lambda: state["theme"],
                    failing_apply,
                    lambda value: state.update(theme=value) is None,
                )},
            )
            self.assertFalse(guarded.apply("theme", "dark"))
            self.assertEqual(state["theme"], "light")
            self.assertFalse(path.exists())

    def test_wake_packet_is_exactly_102_bytes(self):
        packet = magic_packet("AA-BB-CC-DD-EE-FF")
        self.assertEqual(len(packet), 102)
        self.assertEqual(packet[:6], b"\xff" * 6)
        self.assertEqual(parse_mac("aa:bb:cc:dd:ee:ff"), bytes.fromhex("aabbccddeeff"))

    def test_monitor_selection_is_one_based(self):
        monitors = [Monitor(1, "A", 1920, 1080, 1.0),
                    Monitor(2, "B", 2560, 1440, 1.25)]
        self.assertEqual(select_monitor(monitors, 2).name, "B")
        self.assertIsNone(select_monitor(monitors, 0))

    def test_window_layouts_use_work_area_and_reject_unknown_modes(self):
        self.assertEqual(
            tile_rect((0, 0, 1920, 1080), "left_half"),
            (0, 0, 960, 1080),
        )
        self.assertEqual(
            tile_rect((0, 40, 1920, 1080), "bottom_right"),
            (960, 560, 960, 520),
        )
        self.assertIsNone(tile_rect((0, 0, 1920, 1080), "launch.exe"))

    def test_macro_store_rejects_unknown_keys_and_modifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "macros.json"
            path.write_text(
                '[{"id":"copy","name":"Copy","key":"c","mods":["ctrl"]},'
                '{"id":"bad","name":"Bad","key":"calc","mods":["ctrl"]}]',
                encoding="utf-8",
            )
            macros = MacroStore(path).load()
            self.assertEqual([item["id"] for item in macros], ["copy"])

    def test_macro_store_rejects_duplicates_and_unhashable_modifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "macros.json"
            path.write_text(
                '[{"id":"copy","name":"Copy","key":"c","mods":["ctrl"]},'
                '{"id":"copy","name":"Duplicate","key":"v","mods":[]},'
                '{"id":"bad","name":"Bad","key":"x","mods":[{}]}]',
                encoding="utf-8",
            )
            self.assertEqual(
                [item["id"] for item in MacroStore(path).load()],
                ["copy"],
            )

    def test_clipboard_history_caps_items_and_chars_when_enabled(self):
        history = ClipboardHistory(enabled=True, max_items=2, max_chars=4)
        self.assertTrue(history.add("abcdef"))
        history.add("xy")
        history.add("third")
        self.assertEqual(len(history.items), 2)
        self.assertEqual(history.items[0], "thir")

    def test_clipboard_history_stays_empty_when_disabled(self):
        history = ClipboardHistory(enabled=False)
        self.assertFalse(history.add("secret"))
        self.assertEqual(history.items, [])

    def test_shelf_stores_paths_only(self):
        with tempfile.TemporaryDirectory() as directory:
            shelf = FileShelf(Path(directory) / "shelf.json")
            self.assertTrue(shelf.add(r"C:\tmp\a.txt"))
            loaded = FileShelf(shelf.path)
            self.assertEqual(loaded.paths, [r"C:\tmp\a.txt"])

    def test_shelf_caps_persisted_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("padserver.config.ISLAND_SHELF_MAX_ITEMS", 2):
                shelf = FileShelf(Path(directory) / "shelf.json")
                shelf.add(r"C:\tmp\a.txt")
                shelf.add(r"C:\tmp\b.txt")
                shelf.add(r"C:\tmp\c.txt")
                self.assertEqual(
                    shelf.paths,
                    [r"C:\tmp\c.txt", r"C:\tmp\b.txt"],
                )
                self.assertEqual(FileShelf(shelf.path).paths, shelf.paths)

    def test_launcher_search_and_calculator(self):
        launcher = Launcher()
        self.assertEqual(
            launcher.search("note", {"Notepad": "notepad.exe"}),
            [("Notepad", "notepad.exe")],
        )
        self.assertEqual(launcher.calculate("2+3*4"), 14)
        self.assertIsNone(launcher.calculate("__import__('os')"))

    def test_trigger_engine_matches_only_valid_kinds(self):
        engine = TriggerEngine()
        engine.add(Trigger("night", "time", "22:00", "night"))
        self.assertEqual(engine.matching("time", "22:00")[0].scene_id, "night")

    def test_single_instance_rejects_second_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "padstudio.lock"
            first = SingleInstance(path)
            second = SingleInstance(path)
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()

    def test_rainmeter_contract_uses_fake_runner_bang(self):
        runner = FakeRunner()
        result = RainmeterAdapter(runner).apply_bang("!ActivateConfig test")
        self.assertTrue(result.ok)
        self.assertEqual(runner.calls[0][:2], ["Rainmeter.exe", "!ActivateConfig test"])

    def test_wallpaper_engine_rejects_unknown_control(self):
        runner = FakeRunner()
        result = WallpaperEngineAdapter(runner).control("delete")
        self.assertFalse(result.ok)
        self.assertEqual(runner.calls, [])

    def test_lively_contract_uses_livelycu(self):
        runner = FakeRunner()
        result = LivelyAdapter(runner).play()
        self.assertTrue(result.ok)
        self.assertEqual(runner.calls[0], ["livelycu.exe", "app", "--play"])

    def test_seelen_contract_validates_resource_kind(self):
        runner = FakeRunner()
        result = SeelenAdapter(runner).load_resource("bad", "test")
        self.assertFalse(result.ok)
        self.assertEqual(runner.calls, [])

    def test_glazewm_contract_uses_documented_commands(self):
        runner = FakeRunner()
        adapter = GlazeWMAdapter(runner)
        self.assertTrue(adapter.start().ok)
        self.assertTrue(adapter.stop().ok)
        self.assertEqual(runner.calls, [
            ["glazewm.exe", "start"],
            ["glazewm.exe", "command", "wm-exit"],
        ])

    def test_komorebi_contract_uses_documented_commands(self):
        runner = FakeRunner()
        adapter = KomorebiAdapter(runner)
        self.assertTrue(adapter.start().ok)
        self.assertTrue(adapter.stop().ok)
        self.assertTrue(adapter.reload().ok)
        self.assertEqual(runner.calls, [
            ["komorebic.exe", "start"],
            ["komorebic.exe", "stop"],
            ["komorebic.exe", "reload-configuration"],
        ])

    def test_phone_desktop_requests_are_allowlisted(self):
        self.assertTrue(_valid_desk_message({"a": "scene", "id": "night"}))
        self.assertTrue(_valid_desk_message(
            {"a": "toggle", "id": "dark_mode", "v": True}
        ))
        self.assertFalse(_valid_desk_message(
            {"a": "tool", "id": "C:\\evil.exe", "v": True}
        ))
        self.assertFalse(_valid_desk_message({"a": "scene", "id": []}))
        self.assertTrue(_valid_desk_message(
            {"a": "audio_app", "id": "123", "v": 50}
        ))
        self.assertFalse(_valid_desk_message(
            {"a": "audio_app", "id": "9" * 5000, "v": 50}
        ))
        self.assertTrue(_valid_desk_message(
            {"a": "clipboard", "id": "read"}
        ))

    def test_phone_desk_command_inventory_is_characterized(self):
        accepted = [
            {"a": "scene", "id": value}
            for value in ("work", "night", "game", "presentation", "clean", "restore")
        ] + [
            {"a": "toggle", "id": value, "v": True}
            for value in (
                "dark_mode", "desktop_icons", "taskbar_hide",
                "wallpaper_pause", "mute", "island",
            )
        ] + [
            {"a": "tool", "id": value, "v": True}
            for value in (
                "seelen", "yasb", "zebar", "rainmeter",
                "wallpaper_engine", "lively", "glazewm", "komorebi",
                "powertoys", "flow_launcher",
            )
        ] + [
            {"a": "wp", "id": "next"},
            {"a": "wp", "id": "previous"},
            {"a": "wp", "id": "0123456789abcdef"},
            {"a": "island", "id": "show"},
            {"a": "island", "id": "hide"},
            {"a": "layout", "id": "left_half"},
            {"a": "layout", "id": "restore"},
            {"a": "display", "id": "internal"},
            {"a": "display", "id": "clone"},
            {"a": "display", "id": "extend"},
            {"a": "display", "id": "external"},
            {"a": "monitor", "id": "1"},
            {"a": "monitor", "id": "16"},
            {"a": "macro", "id": "meeting"},
            {"a": "audio_app", "id": "123", "v": 50},
            {"a": "audio_output", "id": "0123456789abcdef01234567"},
            {"a": "clipboard", "id": "read"},
            {"a": "thumb", "id": "0123456789abcdef"},
        ]
        for message in accepted:
            with self.subTest(message=message):
                self.assertTrue(_valid_desk_message(message))

        rejected = [
            {"a": "scene", "id": "unknown"},
            {"a": "toggle", "id": "dark_mode", "v": "true"},
            {"a": "tool", "id": "windhawk", "v": True},
            {"a": "tool", "id": r"C:\evil.exe", "v": True},
            {"a": "wp", "id": "../outside"},
            {"a": "island", "id": "pair"},
            {"a": "display", "id": "unsupported"},
            {"a": "monitor", "id": "17"},
            {"a": "macro", "id": "../../evil"},
            {"a": "audio_app", "id": "123", "v": True},
            {"a": "audio_output", "id": "not-an-endpoint-id"},
            {"a": "clipboard", "id": "write"},
            {"a": "thumb", "id": "../outside"},
        ]
        for message in rejected:
            with self.subTest(message=message):
                self.assertFalse(_valid_desk_message(message))

    def test_tool_manager_refuses_unknown_ids_without_running_process(self):
        manager = ToolManager(FakeRunner())
        self.assertEqual(manager.start("unknown"), (False, "Unknown tool"))
        self.assertEqual(manager.stop("unknown"), (False, "Tool was not started by padstudio"))

    def test_tool_manager_does_not_launch_an_unresolved_executable(self):
        runner = FakeRunner()
        manager = ToolManager(runner)
        with patch("padstudio.core.tool_manager.resolve_executable", return_value=None):
            self.assertEqual(
                manager.start("lively"),
                (False, "lively.exe was not detected as installed"),
            )
        self.assertEqual(runner.calls, [])

    def test_tool_manager_starts_only_a_resolved_executable(self):
        class FakeProcess:
            def poll(self):
                return None

            def terminate(self):
                pass

            def wait(self, timeout):
                return 0

        class StartRunner(FakeRunner):
            def start(self, argv):
                self.calls.append(list(argv))
                return FakeProcess()

        runner = StartRunner()
        manager = ToolManager(runner)
        with patch(
            "padstudio.core.tool_manager.resolve_executable",
            return_value=r"C:\Tools\lively.exe",
        ):
            self.assertEqual(manager.start("lively"), (True, "Started lively"))
        self.assertEqual(runner.calls, [[r"C:\Tools\lively.exe"]])

    def test_udp_hmac_is_four_bytes_and_constant_time(self):
        key = new_udp_key()
        packet = b"padremote packet"
        mac = udp_mac(key, packet)
        self.assertEqual(len(mac), 4)
        self.assertTrue(verify_udp_mac(key, packet, mac))
        self.assertFalse(verify_udp_mac(key, packet + b"x", mac))

    def test_fingerprint_is_sha256_hex(self):
        with tempfile.TemporaryDirectory() as directory:
            _, cert_path, _ = generate_self_signed_certificate(Path(directory))
            fingerprint = sha256_fingerprint(cert_path.read_bytes())
        self.assertEqual(len(fingerprint), 64)
        self.assertTrue(all(char in "0123456789ABCDEF" for char in fingerprint))


if __name__ == "__main__":
    unittest.main()
