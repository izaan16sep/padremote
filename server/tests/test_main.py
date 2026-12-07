"""C-04 part 1: --dry-run must not apply or restore any Windows pointer setting.

The banner must say so, and a normal run must keep the C-02 behaviour unchanged.
Nothing here touches the real registry or pointer settings: apply/restore are faked.
"""

from __future__ import annotations

import contextlib
import io
import unittest
from unittest import mock

from padserver import __main__ as entry
from padserver import config, mouse_settings


def banner_text(dry_run: bool, pointer: str = "not touched (--dry-run)") -> str:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        entry.print_banner("123456", dry_run, 48650, 48651, pointer)
    return buffer.getvalue()


class DryRunPointerTests(unittest.TestCase):
    def test_dry_run_skips_apply_restore_and_handlers(self):
        with mock.patch.object(mouse_settings, "apply") as apply, mock.patch.object(
            mouse_settings, "restore"
        ) as restore, mock.patch.object(entry, "install_stop_handlers") as handlers, \
                mock.patch.object(entry.atexit, "register") as register:
            pointer = entry.configure_pointer(dry_run=True)

        apply.assert_not_called()
        restore.assert_not_called()
        handlers.assert_not_called()
        register.assert_not_called()
        self.assertIn("dry-run", pointer)


class LivePointerTests(unittest.TestCase):
    def test_normal_run_applies_and_registers_restore(self):
        with mock.patch.object(mouse_settings, "apply", return_value=True) as apply, \
                mock.patch.object(entry, "install_stop_handlers") as handlers, \
                mock.patch.object(entry.atexit, "register") as register:
            pointer = entry.configure_pointer(dry_run=False)

        apply.assert_called_once_with()
        handlers.assert_called_once_with()
        register.assert_called_once_with(mouse_settings.restore)
        self.assertIn(str(config.MOUSE_SPEED_TARGET), pointer)
        self.assertIn("restored on exit", pointer)

    def test_autofix_off_is_reported_and_still_restorable(self):
        saved = config.MOUSE_AUTOFIX
        config.MOUSE_AUTOFIX = False
        try:
            with mock.patch.object(mouse_settings, "apply", return_value=False), \
                    mock.patch.object(entry, "install_stop_handlers"), \
                    mock.patch.object(entry.atexit, "register") as register:
                pointer = entry.configure_pointer(dry_run=False)
        finally:
            config.MOUSE_AUTOFIX = saved

        # MOUSE_AUTOFIX=False still restores anything a previous run left behind.
        register.assert_called_once_with(mouse_settings.restore)
        self.assertIn("MOUSE_AUTOFIX", pointer)

    def test_failed_apply_is_reported(self):
        with mock.patch.object(mouse_settings, "apply", return_value=False), \
                mock.patch.object(entry, "install_stop_handlers"), \
                mock.patch.object(entry.atexit, "register"):
            pointer = entry.configure_pointer(dry_run=False)

        self.assertIn("could not be changed", pointer)


class BannerTests(unittest.TestCase):
    def test_dry_run_banner_says_no_windows_change(self):
        text = banner_text(dry_run=True)

        self.assertIn("DRY RUN", text)
        self.assertIn("no SendInput, no Windows changes", text)
        self.assertIn("not touched (--dry-run)", text)
        self.assertIn("no Windows pointer setting is changed", text)
        self.assertNotIn("restored when the server stops", text)

    def test_live_banner_keeps_the_restore_note(self):
        text = banner_text(dry_run=False, pointer="Enhance off, speed 10 (restored on exit)")

        self.assertIn("live SendInput", text)
        self.assertNotIn("no Windows changes", text)
        self.assertIn("restored when the server stops", text)


class MainWiringTests(unittest.TestCase):
    """main() itself must honour --dry-run, not just the helper."""

    def run_main(self, argv: list[str]):
        with mock.patch.object(entry.sys, "platform", "win32"), \
                mock.patch.object(entry, "setup_logging"), \
                mock.patch.object(entry, "run_forever"), \
                mock.patch.object(entry, "print_banner"), \
                mock.patch.object(entry.udp_receiver, "UdpReceiver") as receiver, \
                mock.patch.object(entry.control, "ControlServer"), \
                mock.patch.object(entry.inject, "init") as inject_init, \
                mock.patch.object(entry.inject, "shutdown") as inject_shutdown, \
                mock.patch.object(mouse_settings, "apply") as apply, \
                mock.patch.object(mouse_settings, "restore") as restore, \
                mock.patch.object(entry, "install_stop_handlers") as handlers, \
                mock.patch.object(entry.atexit, "register") as register:
            code = entry.main(argv)
        return code, {
            "inject_init": inject_init,
            "inject_shutdown": inject_shutdown,
            "apply": apply,
            "restore": restore,
            "handlers": handlers,
            "register": register,
            "receiver": receiver,
        }

    def test_dry_run_main_touches_nothing(self):
        code, calls = self.run_main(["--dry-run", "--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["apply"].assert_not_called()
        calls["restore"].assert_not_called()
        calls["handlers"].assert_not_called()
        calls["register"].assert_not_called()
        calls["inject_init"].assert_not_called()
        self.assertTrue(calls["receiver"].call_args.kwargs["dry_run"])

    def test_live_main_applies_and_restores(self):
        code, calls = self.run_main(["--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["apply"].assert_called_once_with()
        calls["restore"].assert_called_once_with()
        calls["inject_init"].assert_called_once_with()
        self.assertFalse(calls["receiver"].call_args.kwargs["dry_run"])


if __name__ == "__main__":
    unittest.main()
