"""C-02 pointer settings: apply/restore round trip, crash recovery, already-off case.

Every Windows call is faked; nothing here touches the real registry or pointer settings.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from padserver import config, mouse_settings


class FakeSystem:
    """Stands in for mouse_settings._SystemCalls."""

    def __init__(self, mouse=(1, 10, 1), speed=12, available=True) -> None:
        self.mouse = list(mouse)
        self.speed = speed
        self.is_available = available
        self.calls: list[tuple[str, object]] = []
        self.fail_writes = False

    def available(self) -> bool:
        return self.is_available

    def get_mouse(self):
        return None if self.mouse is None else list(self.mouse)

    def set_mouse(self, values) -> bool:
        if self.fail_writes:
            return False
        self.calls.append(("set_mouse", tuple(values)))
        self.mouse = list(values)
        return True

    def get_speed(self):
        return self.speed

    def set_speed(self, speed) -> bool:
        if self.fail_writes:
            return False
        self.calls.append(("set_speed", speed))
        self.speed = speed
        return True

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self.calls]


class MouseSettingsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.backup = Path(self.tempdir.name) / "mouse_backup.json"

        self._saved = (
            mouse_settings._syscalls,
            config.MOUSE_BACKUP_PATH,
            config.MOUSE_AUTOFIX,
            config.MOUSE_SPEED_TARGET,
        )
        self.system = FakeSystem()
        mouse_settings._syscalls = self.system
        config.MOUSE_BACKUP_PATH = self.backup
        config.MOUSE_AUTOFIX = True
        config.MOUSE_SPEED_TARGET = 10

    def tearDown(self) -> None:
        (
            mouse_settings._syscalls,
            config.MOUSE_BACKUP_PATH,
            config.MOUSE_AUTOFIX,
            config.MOUSE_SPEED_TARGET,
        ) = self._saved
        self.tempdir.cleanup()

    def read_backup(self) -> dict:
        return json.loads(self.backup.read_text(encoding="utf-8"))


class ApplyAndRestoreTests(MouseSettingsTestCase):
    def test_round_trip_restores_the_user_values_exactly(self):
        applied = mouse_settings.apply()
        self.assertTrue(applied)
        self.assertEqual(self.system.mouse, [1, 10, 0])   # acceleration flag off
        self.assertEqual(self.system.speed, 10)
        self.assertTrue(self.backup.exists())

        saved = self.read_backup()
        self.assertEqual(saved["mouse"], [1, 10, 1])
        self.assertEqual(saved["speed"], 12)
        self.assertTrue(saved["enhance_changed"])
        self.assertTrue(saved["speed_changed"])

        self.assertTrue(mouse_settings.restore())
        self.assertEqual(self.system.mouse, [1, 10, 1])
        self.assertEqual(self.system.speed, 12)
        self.assertFalse(self.backup.exists())

    def test_apply_writes_speed_after_acceleration(self):
        mouse_settings.apply()
        self.assertEqual(self.system.names, ["set_mouse", "set_speed"])

    def test_restore_is_idempotent(self):
        mouse_settings.apply()
        self.assertTrue(mouse_settings.restore())
        calls_after = list(self.system.calls)
        self.assertFalse(mouse_settings.restore())
        self.assertEqual(self.system.calls, calls_after)

    def test_no_backup_means_nothing_to_restore(self):
        self.assertFalse(mouse_settings.restore())
        self.assertEqual(self.system.calls, [])

    def test_autofix_off_leaves_windows_alone(self):
        config.MOUSE_AUTOFIX = False
        self.assertFalse(mouse_settings.apply())
        self.assertEqual(self.system.calls, [])
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.system.speed, 12)

    def test_non_windows_leaves_settings_alone(self):
        self.system.is_available = False
        self.assertFalse(mouse_settings.apply())
        self.assertEqual(self.system.calls, [])
        self.assertFalse(self.backup.exists())

    def test_unreadable_settings_are_not_touched(self):
        self.system.mouse = None
        self.assertFalse(mouse_settings.apply())
        self.assertEqual(self.system.calls, [])
        self.assertFalse(self.backup.exists())

    def test_failed_write_keeps_the_backup_for_the_next_start(self):
        mouse_settings.apply()
        self.system.fail_writes = True
        self.assertFalse(mouse_settings.restore())
        self.assertTrue(self.backup.exists())

    def test_backup_is_kept_when_apply_cannot_write_it(self):
        config.MOUSE_BACKUP_PATH = Path(self.tempdir.name) / "nope" / "mouse_backup.json"
        Path(self.tempdir.name, "nope").write_text("not a directory", encoding="utf-8")
        self.assertFalse(mouse_settings.apply())
        self.assertEqual(self.system.calls, [])
        self.assertEqual(self.system.speed, 12)


class AlreadyOriginalTests(MouseSettingsTestCase):
    def test_enhance_already_off_is_left_off(self):
        self.system.mouse = [1, 10, 0]
        self.assertTrue(mouse_settings.apply())
        self.assertEqual(self.system.names, ["set_speed"])   # acceleration never written
        self.assertEqual(self.system.mouse, [1, 10, 0])
        self.assertFalse(self.read_backup()["enhance_changed"])

        self.system.calls.clear()
        self.assertTrue(mouse_settings.restore())
        self.assertEqual(self.system.names, ["set_speed"])   # and not turned back on
        self.assertEqual(self.system.mouse, [1, 10, 0])
        self.assertFalse(self.backup.exists())

    def test_everything_already_correct_writes_nothing(self):
        self.system.mouse = [1, 10, 0]
        self.system.speed = 10
        self.assertTrue(mouse_settings.apply())
        self.assertEqual(self.system.calls, [])
        saved = self.read_backup()
        self.assertFalse(saved["enhance_changed"])
        self.assertFalse(saved["speed_changed"])

        self.assertTrue(mouse_settings.restore())
        self.assertEqual(self.system.calls, [])
        self.assertFalse(self.backup.exists())

    def test_restore_skips_a_value_the_user_already_fixed(self):
        mouse_settings.apply()
        # The user put Enhance pointer precision back on by hand while the server ran.
        self.system.mouse = [1, 10, 1]
        self.system.calls.clear()

        self.assertTrue(mouse_settings.restore())
        self.assertEqual(self.system.names, ["set_speed"])   # speed only
        self.assertEqual(self.system.mouse, [1, 10, 1])


class CrashRecoveryTests(MouseSettingsTestCase):
    def write_crashed_backup(self, mouse=(1, 10, 1), speed=12) -> None:
        self.backup.write_text(
            json.dumps(
                {
                    "version": mouse_settings.BACKUP_VERSION,
                    "mouse": list(mouse),
                    "speed": speed,
                    "enhance_changed": True,
                    "speed_changed": True,
                    "saved_at": "2026-12-07T00:00:00+00:00",
                }
            ),
            encoding="utf-8",
        )

    def test_apply_repairs_the_previous_run_first(self):
        # A previous run was killed: Windows still has the modified values.
        self.system.mouse = [1, 10, 0]
        self.system.speed = 10
        self.write_crashed_backup()

        self.assertTrue(mouse_settings.apply())

        # The first thing that happened was the repair back to the user's values.
        self.assertEqual(self.system.calls[0], ("set_mouse", (1, 10, 1)))
        self.assertEqual(self.system.calls[1], ("set_speed", 12))
        # Then the settings were applied again for this run.
        self.assertEqual(self.system.mouse, [1, 10, 0])
        self.assertEqual(self.system.speed, 10)
        self.assertEqual(self.read_backup()["speed"], 12)

    def test_recover_alone_fixes_and_deletes(self):
        self.system.mouse = [1, 10, 0]
        self.system.speed = 10
        self.write_crashed_backup()

        self.assertTrue(mouse_settings.recover())
        self.assertEqual(self.system.mouse, [1, 10, 1])
        self.assertEqual(self.system.speed, 12)
        self.assertFalse(self.backup.exists())
        self.assertFalse(mouse_settings.recover())

    def test_corrupt_backup_is_ignored(self):
        self.backup.write_text("{not json", encoding="utf-8")
        self.assertIsNone(mouse_settings._read_backup())
        self.assertTrue(mouse_settings.apply())
        self.assertEqual(self.system.mouse, [1, 10, 0])


class ConstantTests(unittest.TestCase):
    def test_only_sendchange_is_ever_used(self):
        self.assertEqual(mouse_settings.SPIF_SENDCHANGE, 0x02)
        # SPIF_UPDATEINIFILE must not exist here: nothing may be written to the registry.
        self.assertFalse(hasattr(mouse_settings, "SPIF_UPDATEINIFILE"))

    def test_spi_ids_match_winuser(self):
        self.assertEqual(mouse_settings.SPI_GETMOUSE, 0x0003)
        self.assertEqual(mouse_settings.SPI_SETMOUSE, 0x0004)
        self.assertEqual(mouse_settings.SPI_GETMOUSESPEED, 0x0070)
        self.assertEqual(mouse_settings.SPI_SETMOUSESPEED, 0x0071)


if __name__ == "__main__":
    unittest.main()
