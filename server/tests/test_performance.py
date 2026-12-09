"""C-14 PC performance mode: round trip, backup, crash recovery, best-effort steps.

Every Windows and powercfg call is faked; nothing here changes a real setting.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from padserver import __main__ as entry
from padserver import config, performance

BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
POWER_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"
HIGH = performance.HIGH_PERFORMANCE_GUID
ULTIMATE = performance.ULTIMATE_GUID


class FakeSystem:
    """Stands in for performance._SystemCalls: powercfg plus the two kernel32 calls."""

    def __init__(self, active=BALANCED, plans=None, wifi=None) -> None:
        self.active = active
        self.plans = plans if plans is not None else [
            (BALANCED, "Balanced"),
            (HIGH, "High performance"),
            (ULTIMATE, "Ultimate Performance"),
        ]
        self.wifi = wifi if wifi is not None else {
            BALANCED: (1, 1),
            HIGH: (1, 1),
            ULTIMATE: (1, 1),
        }
        self.is_available = True
        self.denied = False            # powercfg /setactive e.a. "Access is denied"
        self.fail_es = False
        self.fail_throttle = False
        self.throttling = 0            # PROCESS_POWER_THROTTLING_EXECUTION_SPEED bit
        self.exec_state = 0
        self.commands: list[list[str]] = []
        self.changes: list[tuple[str, object]] = []
        self.backup_path: Path | None = None
        self.backup_seen: list[bool] = []

    def available(self) -> bool:
        return self.is_available

    def _record(self, name: str, value: object) -> None:
        self.changes.append((name, value))
        if self.backup_path is not None:
            self.backup_seen.append(self.backup_path.exists())

    def set_thread_execution_state(self, flags: int) -> bool:
        self._record("execution_state", flags)
        if self.fail_es:
            return False
        self.exec_state = flags
        return True

    def get_process_throttling(self) -> int:
        return self.throttling

    def set_process_throttling(self, state_mask: int) -> bool:
        self._record("throttling", state_mask)
        if self.fail_throttle:
            return False
        self.throttling = state_mask
        return True

    def name(self, guid: str) -> str:
        return dict(self.plans).get(guid, "")

    def run_powercfg(self, args: list[str]) -> tuple[int, str]:
        self.commands.append(list(args))
        verb = args[0].lower()
        if verb in ("/setactive", "/setacvalueindex", "/setdcvalueindex"):
            self._record("powercfg", " ".join(args))
            if self.denied:
                return 1, "Access is denied."

        if verb == "/getactivescheme":
            return 0, f"Power Scheme GUID: {self.active}  ({self.name(self.active)})"
        if verb == "/list":
            return 0, "\n".join(
                f"Power Scheme GUID: {guid}  ({name})" for guid, name in self.plans
            )
        if verb == "/query":
            values = self.wifi.get(args[1].lower())
            if values is None:
                return 1, "Unable to perform operation."
            ac, dc = values
            return 0, (
                "Power Scheme GUID: " + args[1] + "\n"
                f"  Current AC Power Setting Index: 0x{ac:08x}\n"
                f"  Current DC Power Setting Index: 0x{dc:08x}"
            )
        if verb == "/setactive":
            self.active = args[1].lower()
            return 0, ""
        if verb in ("/setacvalueindex", "/setdcvalueindex"):
            scheme = args[1].lower()
            ac, dc = self.wifi.get(scheme, (1, 1))
            value = int(args[4])
            self.wifi[scheme] = (value, dc) if verb == "/setacvalueindex" else (ac, value)
            return 0, ""
        return 1, ""

    @property
    def change_verbs(self) -> set[str]:
        return {
            command[0].lower()
            for command in self.commands
            if command[0].lower()
            in ("/setactive", "/setacvalueindex", "/setdcvalueindex", "/create", "/delete")
        }


class PerformanceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.backup = Path(self.tempdir.name) / "performance_backup.json"

        self._saved = (
            performance._syscalls,
            config.PERFORMANCE_BACKUP_PATH,
            config.PERFORMANCE_AUTOFIX,
        )
        self.system = FakeSystem()
        self.system.backup_path = self.backup
        performance._syscalls = self.system
        config.PERFORMANCE_BACKUP_PATH = self.backup
        config.PERFORMANCE_AUTOFIX = True

    def tearDown(self) -> None:
        (
            performance._syscalls,
            config.PERFORMANCE_BACKUP_PATH,
            config.PERFORMANCE_AUTOFIX,
        ) = self._saved
        self.tempdir.cleanup()

    def read_backup(self) -> dict:
        return json.loads(self.backup.read_text(encoding="utf-8"))

    def statuses(self, steps) -> dict[str, str]:
        return {step.name: step.status for step in steps}


class ApplyAndRestoreTests(PerformanceTestCase):
    def test_round_trip_restores_the_user_settings_exactly(self):
        self.system.throttling = performance.PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        steps = performance.apply()
        statuses = self.statuses(steps)

        self.assertEqual(statuses["Keep PC awake"], performance.APPLIED)
        self.assertEqual(statuses["Process throttling"], performance.APPLIED)
        self.assertEqual(statuses["Power plan"], performance.APPLIED)
        self.assertEqual(statuses["Wi-Fi power saving"], performance.APPLIED)
        self.assertEqual(self.system.active, ULTIMATE)
        self.assertEqual(self.system.wifi[ULTIMATE], (0, 0))
        self.assertEqual(self.system.throttling, 0)
        self.assertEqual(
            self.system.exec_state,
            performance.ES_CONTINUOUS | performance.ES_SYSTEM_REQUIRED,
        )

        saved = self.read_backup()
        self.assertEqual(saved["plan_before"], BALANCED)
        self.assertEqual(saved["wifi_ac_before"], 1)
        self.assertEqual(saved["wifi_dc_before"], 1)
        self.assertTrue(saved["plan_changed"])
        self.assertTrue(saved["wifi_ac_changed"])
        self.assertTrue(saved["wifi_dc_changed"])
        self.assertTrue(saved["throttling_changed"])

        self.assertTrue(performance.restore())
        self.assertEqual(self.system.active, BALANCED)
        self.assertEqual(self.system.wifi[ULTIMATE], (1, 1))
        self.assertEqual(
            self.system.throttling, performance.PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        )
        self.assertEqual(self.system.exec_state, performance.ES_CONTINUOUS)
        self.assertFalse(self.backup.exists())

    def test_backup_is_written_before_every_change(self):
        self.system.throttling = performance.PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        performance.apply()

        self.assertTrue(self.system.backup_seen)
        self.assertTrue(all(self.system.backup_seen))
        self.assertEqual(self.system.changes[0][0], "execution_state")

    def test_restore_is_idempotent(self):
        performance.apply()
        self.assertTrue(performance.restore())
        calls_after = list(self.system.changes)
        self.assertFalse(performance.restore())
        self.assertEqual(self.system.changes, calls_after)

    def test_no_backup_means_nothing_to_restore(self):
        self.assertFalse(performance.restore())
        self.assertEqual(self.system.changes, [])

    def test_autofix_off_leaves_windows_alone(self):
        config.PERFORMANCE_AUTOFIX = False
        steps = performance.apply()

        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].status, performance.SKIPPED)
        self.assertIn("PERFORMANCE_AUTOFIX", steps[0].detail)
        self.assertEqual(self.system.changes, [])
        self.assertFalse(self.backup.exists())

    def test_non_windows_leaves_settings_alone(self):
        self.system.is_available = False
        steps = performance.apply()

        self.assertEqual(steps[0].status, performance.SKIPPED)
        self.assertEqual(self.system.changes, [])
        self.assertFalse(self.backup.exists())

    def test_backup_write_failure_means_no_change(self):
        config.PERFORMANCE_BACKUP_PATH = Path(self.tempdir.name) / "nope" / "backup.json"
        Path(self.tempdir.name, "nope").write_text("not a directory", encoding="utf-8")

        steps = performance.apply()
        self.assertEqual(steps[0].status, performance.SKIPPED)
        self.assertIn("backup", steps[0].detail)
        self.assertEqual(self.system.changes, [])
        self.assertEqual(self.system.active, BALANCED)

    def test_failed_restore_keeps_the_backup(self):
        performance.apply()
        self.system.denied = True
        self.assertFalse(performance.restore())
        self.assertTrue(self.backup.exists())


class MinimalChangeTests(PerformanceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.system.active = HIGH
        self.system.wifi[HIGH] = (0, 1)   # AC is already Maximum Performance

    def test_only_the_differing_wifi_value_is_written(self):
        steps = performance.apply()

        self.assertEqual(self.statuses(steps)["Power plan"], performance.ALREADY)
        self.assertEqual(self.statuses(steps)["Wi-Fi power saving"], performance.APPLIED)
        self.assertNotIn("/setacvalueindex", self.system.change_verbs)
        self.assertIn("/setdcvalueindex", self.system.change_verbs)
        saved = self.read_backup()
        self.assertFalse(saved["wifi_ac_changed"])
        self.assertTrue(saved["wifi_dc_changed"])
        self.assertFalse(saved["plan_changed"])

        self.system.commands.clear()
        self.assertTrue(performance.restore())
        self.assertNotIn("/setacvalueindex", self.system.change_verbs)
        self.assertIn("/setdcvalueindex", self.system.change_verbs)
        self.assertEqual(self.system.wifi[HIGH], (0, 1))
        self.assertEqual(self.system.active, HIGH)

    def test_restore_skips_a_value_the_user_already_fixed(self):
        performance.apply()
        # The user set DC back by hand while the server ran.
        self.system.wifi[HIGH] = (0, 1)
        self.system.commands.clear()

        self.assertTrue(performance.restore())
        self.assertNotIn("/setdcvalueindex", self.system.change_verbs)
        self.assertEqual(self.system.wifi[HIGH], (0, 1))
        self.assertFalse(self.backup.exists())

    def test_everything_already_correct_only_keeps_the_pc_awake(self):
        self.system.wifi[HIGH] = (0, 0)
        steps = performance.apply()

        self.assertEqual(self.statuses(steps)["Power plan"], performance.ALREADY)
        self.assertEqual(self.statuses(steps)["Wi-Fi power saving"], performance.ALREADY)
        self.assertEqual(self.system.change_verbs, set())   # no powercfg change at all
        self.assertTrue(self.backup.exists())               # still needed for the awake request

        self.assertTrue(performance.restore())
        self.assertFalse(self.backup.exists())


class CrashRecoveryTests(PerformanceTestCase):
    def write_crashed_backup(self) -> None:
        self.backup.write_text(
            json.dumps(
                {
                    "version": performance.BACKUP_VERSION,
                    "keep_awake": True,
                    "throttling_changed": False,
                    "throttling_before": 0,
                    "plan_changed": True,
                    "plan_before": BALANCED,
                    "plan_target": ULTIMATE,
                    "wifi_scheme": ULTIMATE,
                    "wifi_ac_before": 1,
                    "wifi_dc_before": 1,
                    "wifi_ac_changed": True,
                    "wifi_dc_changed": True,
                    "saved_at": "2026-12-08T00:00:00+00:00",
                }
            ),
            encoding="utf-8",
        )

    def test_apply_repairs_the_previous_run_first(self):
        # A previous run was killed: Windows still has the modified values.
        self.system.active = ULTIMATE
        self.system.wifi[ULTIMATE] = (0, 0)
        self.write_crashed_backup()

        self.assertTrue(performance.apply())

        # The user's plan was put back first, and this run switched again afterwards.
        setactive = [c[1] for c in self.system.commands if c[0].lower() == "/setactive"]
        self.assertIn(BALANCED, setactive)
        self.assertEqual(setactive[-1], ULTIMATE)
        self.assertLess(setactive.index(BALANCED), len(setactive) - 1)
        self.assertEqual(self.system.wifi[ULTIMATE], (0, 0))
        self.assertEqual(self.system.active, ULTIMATE)
        self.assertEqual(self.read_backup()["plan_before"], BALANCED)

    def test_recover_alone_fixes_and_deletes(self):
        self.system.active = ULTIMATE
        self.system.wifi[ULTIMATE] = (0, 0)
        self.write_crashed_backup()

        self.assertTrue(performance.recover())
        self.assertEqual(self.system.active, BALANCED)
        self.assertEqual(self.system.wifi[ULTIMATE], (1, 1))
        self.assertFalse(self.backup.exists())
        self.assertFalse(performance.recover())

    def test_corrupt_backup_is_ignored(self):
        self.backup.write_text("{not json", encoding="utf-8")
        self.assertIsNone(performance._read_backup())
        self.assertTrue(performance.apply())
        self.assertEqual(self.system.active, ULTIMATE)


class BestEffortTests(PerformanceTestCase):
    def test_powercfg_refusal_skips_only_that_step(self):
        self.system.throttling = performance.PROCESS_POWER_THROTTLING_EXECUTION_SPEED
        self.system.denied = True

        steps = performance.apply()
        statuses = self.statuses(steps)

        self.assertEqual(statuses["Keep PC awake"], performance.APPLIED)
        self.assertEqual(statuses["Process throttling"], performance.APPLIED)
        self.assertEqual(statuses["Power plan"], performance.SKIPPED)
        self.assertEqual(statuses["Wi-Fi power saving"], performance.SKIPPED)
        self.assertIn("administrator", steps[2].detail)
        self.assertIn("administrator", steps[3].detail)

        # Nothing was changed, so the denied run still restores cleanly.
        self.system.denied = False
        self.assertTrue(performance.restore())

    def test_awake_failure_does_not_stop_the_other_steps(self):
        self.system.fail_es = True

        steps = performance.apply()
        statuses = self.statuses(steps)

        self.assertEqual(statuses["Keep PC awake"], performance.SKIPPED)
        self.assertEqual(statuses["Power plan"], performance.APPLIED)
        self.assertEqual(statuses["Wi-Fi power saving"], performance.APPLIED)

    def test_an_unexpected_exception_never_stops_the_server(self):
        with mock.patch.object(
            self.system, "get_process_throttling", side_effect=OSError("boom")
        ), mock.patch.object(performance.log, "exception") as logged:
            steps = performance.apply()

        logged.assert_called_once()
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].status, performance.SKIPPED)
        self.assertIn("unexpected error", steps[0].detail)
        self.assertFalse(self.backup.exists())

    def test_restore_never_raises_when_a_call_explodes(self):
        performance.apply()
        with mock.patch.object(
            self.system, "set_thread_execution_state", side_effect=OSError("boom")
        ), mock.patch.object(performance.log, "exception"):
            self.assertFalse(performance.restore())

        self.assertTrue(self.backup.exists())   # kept so the next start can finish

    def test_no_plan_creation_or_deletion_is_ever_used(self):
        performance.apply()
        performance.restore()

        self.assertNotIn("/create", self.system.change_verbs)
        self.assertNotIn("/delete", self.system.change_verbs)
        for command in self.system.commands:
            self.assertIn(
                command[0].lower(),
                {
                    "/getactivescheme",
                    "/list",
                    "/query",
                    "/setactive",
                    "/setacvalueindex",
                    "/setdcvalueindex",
                },
            )

    def test_no_performance_plan_is_skipped_but_the_rest_applies(self):
        self.system.plans = [(BALANCED, "Balanced"), (POWER_SAVER, "Power saver")]
        self.system.wifi = {BALANCED: (1, 1)}

        steps = performance.apply()
        statuses = self.statuses(steps)

        self.assertEqual(statuses["Power plan"], performance.SKIPPED)
        self.assertIn("no High performance", steps[2].detail)
        self.assertEqual(statuses["Wi-Fi power saving"], performance.APPLIED)
        self.assertEqual(self.system.wifi[BALANCED], (0, 0))

    def test_plan_choice_keeps_a_plan_already_in_use(self):
        plans = [(BALANCED, "Balanced"), (HIGH, "High performance"), (ULTIMATE, "Ultimate Performance")]
        self.assertEqual(performance.choose_plan(plans, HIGH), (HIGH, "High performance"))
        self.assertEqual(performance.choose_plan(plans, BALANCED), (ULTIMATE, "Ultimate Performance"))
        self.assertIsNone(performance.choose_plan([(BALANCED, "Balanced")], BALANCED))


class DryRunTests(PerformanceTestCase):
    def test_dry_run_does_not_apply_recover_restore_or_register(self):
        with mock.patch.object(performance, "apply") as apply, \
                mock.patch.object(performance, "recover") as recover, \
                mock.patch.object(performance, "restore") as restore, \
                mock.patch.object(entry.atexit, "register") as register:
            steps = entry.configure_performance(dry_run=True)

        apply.assert_not_called()
        recover.assert_not_called()
        restore.assert_not_called()
        register.assert_not_called()
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].status, performance.SKIPPED)
        self.assertIn("--dry-run", steps[0].detail)
        self.assertEqual(self.system.changes, [])

    def test_dry_run_banner_line_mentions_no_change(self):
        steps = entry.configure_performance(dry_run=True)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            entry.print_banner(
                "123456", True, 48650, 48651, "not touched (--dry-run)",
                ["192.168.43.5"], [step.line() for step in steps],
            )
        text = buffer.getvalue()
        self.assertIn("Performance:", text)
        self.assertIn("skipped (--dry-run", text)


class PlanParsingTests(unittest.TestCase):
    def test_plan_names_with_parentheses_and_active_marker(self):
        text = (
            "Existing Power Schemes (* Active)\n"
            "-----------------------------------\n"
            "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)\n"
            "Power Scheme GUID: fb5220ff-7e1a-47aa-9a42-50ffbf45c673  "
            "(HP Optimized (Modern Standby)) *\n"
        )
        self.assertEqual(
            performance._parse_plans(text),
            [
                (BALANCED, "Balanced"),
                ("fb5220ff-7e1a-47aa-9a42-50ffbf45c673", "HP Optimized (Modern Standby)"),
            ],
        )


class ConstantTests(unittest.TestCase):
    def test_powercfg_ids_match_section_5_6_2(self):
        self.assertEqual(
            performance.WIFI_SUBGROUP, "19cbb8fa-5279-450e-9fac-8a3d5fedd0c1"
        )
        self.assertEqual(
            performance.WIFI_POWER_SETTING, "12bbebe6-58d6-4636-95bb-3217ef867c1a"
        )
        self.assertEqual(performance.MAXIMUM_PERFORMANCE, 0)
        self.assertEqual(performance.ES_CONTINUOUS, 0x80000000)
        self.assertEqual(performance.ES_SYSTEM_REQUIRED, 0x00000001)
        self.assertEqual(performance.PROCESS_POWER_THROTTLING_EXECUTION_SPEED, 0x1)


if __name__ == "__main__":
    unittest.main()
