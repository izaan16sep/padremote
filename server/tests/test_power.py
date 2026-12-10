"""M6 power: every Windows call is faked; only the fixed intent table can run."""

from __future__ import annotations

import subprocess
import unittest
from unittest import mock

from padserver import config, power


def done(code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=b"", stderr=b"")


class CommandTableTests(unittest.TestCase):
    def test_commands_match_section_8(self):
        d = str(config.POWER_DELAY_S)
        self.assertEqual(power.command_for("restart"), ["shutdown", "/r", "/t", d])
        self.assertEqual(power.command_for("shutdown"), ["shutdown", "/s", "/t", d])
        self.assertEqual(power.command_for("cancel"), ["shutdown", "/a"])
        self.assertEqual(
            power.command_for("sleep"),
            ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
        )

    def test_lock_has_no_command_and_unknown_names_have_none(self):
        self.assertIsNone(power.command_for("lock"))
        self.assertIsNone(power.command_for("format c:"))

    def test_the_delay_is_30_seconds(self):
        self.assertEqual(config.POWER_DELAY_S, 30)


class PerformTests(unittest.TestCase):
    def test_restart_runs_shutdown_with_the_delay(self):
        with mock.patch.object(power, "_run", return_value=done()) as run:
            result = power.perform("restart")
        run.assert_called_once_with(["shutdown", "/r", "/t", "30"])
        self.assertTrue(result.ok)

    def test_cancel_runs_shutdown_abort(self):
        with mock.patch.object(power, "_run", return_value=done()) as run:
            power.perform("cancel")
        run.assert_called_once_with(["shutdown", "/a"])

    def test_lock_calls_lock_workstation_and_runs_no_process(self):
        with mock.patch.object(power, "_lock_workstation", return_value=True) as lock, \
                mock.patch.object(power, "_run") as run:
            result = power.perform("lock")
        lock.assert_called_once_with()
        run.assert_not_called()
        self.assertTrue(result.ok)

    def test_a_refused_command_is_a_result_not_an_exception(self):
        with mock.patch.object(power, "_run", return_value=done(1190)):
            result = power.perform("shutdown")
        self.assertFalse(result.ok)
        self.assertIn("1190", result.detail)

    def test_a_timeout_and_an_oserror_are_contained(self):
        with mock.patch.object(power, "_run", side_effect=subprocess.TimeoutExpired("x", 5)):
            self.assertFalse(power.perform("sleep").ok)
        with mock.patch.object(power, "_run", side_effect=OSError("no exe")):
            self.assertFalse(power.perform("sleep").ok)

    def test_unknown_or_non_string_actions_run_nothing(self):
        with mock.patch.object(power, "_run") as run, \
                mock.patch.object(power, "_lock_workstation") as lock:
            for bad in ("reboot", "", None, 5, ["lock"], "lock; calc"):
                with self.subTest(bad=bad):
                    self.assertFalse(power.perform(bad).ok)
        run.assert_not_called()
        lock.assert_not_called()

    def test_dry_run_touches_nothing(self):
        with mock.patch.object(power, "_run") as run, \
                mock.patch.object(power, "_lock_workstation") as lock:
            for action in power.ACTIONS:
                self.assertEqual(power.perform(action, dry_run=True).detail, "dry-run")
        run.assert_not_called()
        lock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
