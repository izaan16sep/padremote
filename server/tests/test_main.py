"""C-04 part 1: --dry-run must not apply or restore any Windows pointer setting.

The banner must say so, and a normal run must keep the C-02 behaviour unchanged.
Nothing here touches the real registry or pointer settings: apply/restore are faked.
"""

from __future__ import annotations

import contextlib
import io
import unittest
from contextlib import ExitStack
from unittest import mock

from padserver import __main__ as entry
from padserver import config, mouse_settings, pairing


def banner_text(
    dry_run: bool,
    pointer: str = "not touched (--dry-run)",
    lan_ips: list[str] | None = None,
    performance_lines: list[str] | None = None,
) -> str:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        entry.print_banner(
            "123456", dry_run, 48650, 48651, pointer,
            ["192.168.43.5"] if lan_ips is None else lan_ips,
            ["Keep PC awake: applied"] if performance_lines is None else performance_lines,
        )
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
        self.assertIn("no Windows setting is changed", text)
        self.assertNotIn("restored when the server stops", text)

    def test_banner_lists_each_performance_step(self):
        text = banner_text(
            dry_run=False,
            performance_lines=[
                "Keep PC awake: applied",
                "Power plan: already set (High performance)",
                "Wi-Fi power saving: skipped (powercfg refused (may need administrator rights))",
            ],
        )

        self.assertIn("Performance:", text)
        self.assertIn("Keep PC awake: applied", text)
        self.assertIn("Power plan: already set (High performance)", text)
        self.assertIn("may need administrator rights", text)

    def test_live_banner_keeps_the_restore_note(self):
        text = banner_text(dry_run=False, pointer="Enhance off, speed 10 (restored on exit)")

        self.assertIn("live SendInput", text)
        self.assertNotIn("no Windows changes", text)
        self.assertIn("restored when the server stops", text)

    def test_banner_shows_the_lan_ip_for_manual_pairing(self):
        text = banner_text(dry_run=False, lan_ips=["192.168.43.5", "10.0.0.7"])

        self.assertIn("LAN IP    : 192.168.43.5, 10.0.0.7", text)
        self.assertIn("type the LAN IP and the PIN", text)

    def test_banner_says_what_to_do_without_a_lan_ip(self):
        text = banner_text(dry_run=False, lan_ips=[])

        self.assertIn("none found - run ipconfig", text)


class LanAddressTests(unittest.TestCase):
    def test_format_joins_addresses(self):
        self.assertEqual(entry.format_lan_ips(["192.168.43.5"]), "192.168.43.5")
        self.assertEqual(entry.format_lan_ips(["10.0.0.2", "192.168.1.4"]), "10.0.0.2, 192.168.1.4")

    def test_format_falls_back_to_ipconfig_hint(self):
        self.assertEqual(entry.format_lan_ips([]), "none found - run ipconfig")

    def test_local_addresses_are_private_and_unique(self):
        addresses = entry.local_ipv4_addresses()

        self.assertIsInstance(addresses, list)
        self.assertEqual(len(addresses), len(set(addresses)))
        for ip in addresses:
            with self.subTest(ip=ip):
                self.assertTrue(entry.control.is_private_lan(ip))


class MainWiringTests(unittest.TestCase):
    """main() itself must honour --dry-run, --no-tray and the unpaired startup QR."""

    def run_main(self, argv: list[str], session=None, settings=None):
        output = io.StringIO()
        with ExitStack() as stack:

            def patch(obj, name, **kwargs):
                return stack.enter_context(mock.patch.object(obj, name, **kwargs))

            patch(entry.sys, "platform", new="win32")
            setup_logging = patch(entry, "setup_logging")
            configured = {
                "performance_mode": True,
                "log_level": "INFO",
            }
            configured.update(settings or {})

            class RuntimeSettings:
                def get(self, key):
                    return configured.get(key)

            patch(entry, "SettingsStore", return_value=RuntimeSettings())
            patch(entry, "run_forever")
            tls = patch(entry, "build_tls_context", return_value=(object(), "A" * 64))
            patch(
                entry, "build_pairing",
                return_value=session or pairing.PairingSession("111111", pairing.TokenStore()),
            )
            patch(entry, "apply_firewall", return_value=["rules ok"])
            discovery = patch(entry, "start_discovery", return_value=None)
            tray = patch(
                entry, "start_tray",
                return_value=entry.tray.TrayStatus(True, "started"),
            )
            qr = patch(
                entry, "start_pairing_window",
                return_value=entry.qrwindow.WindowStatus(True, "opened (QR image ready)"),
            )
            island = patch(entry, "start_island", return_value="started")
            receiver = patch(entry.udp_receiver, "UdpReceiver")
            server = patch(entry.control, "ControlServer")
            inject_init = patch(entry.inject, "init")
            inject_shutdown = patch(entry.inject, "shutdown")
            inject_release = patch(entry.inject, "release_all")
            apply = patch(mouse_settings, "apply")
            restore = patch(mouse_settings, "restore")
            perf_apply = patch(entry.performance, "apply", return_value=[])
            perf_recover = patch(entry.performance, "recover")
            perf_restore = patch(entry.performance, "restore")
            handlers = patch(entry, "install_stop_handlers")
            register = patch(entry.atexit, "register")
            local_ips = patch(
                entry, "local_ipv4_addresses", return_value=["192.168.43.5"]
            )
            banner = patch(entry, "print_banner")
            with contextlib.redirect_stdout(output):
                code = entry.main(argv)
        return code, {
            "inject_init": inject_init,
            "inject_shutdown": inject_shutdown,
            "inject_release": inject_release,
            "apply": apply,
            "restore": restore,
            "perf_apply": perf_apply,
            "perf_recover": perf_recover,
            "perf_restore": perf_restore,
            "handlers": handlers,
            "register": register,
            "receiver": receiver,
            "banner": banner,
            "local_ips": local_ips,
            "discovery": discovery,
            "tray": tray,
            "qr": qr,
            "island": island,
            "server": server,
            "tls": tls,
            "setup_logging": setup_logging,
            "output": output.getvalue(),
        }

    def test_runtime_settings_control_server_performance_and_logging(self):
        previous = config.PERFORMANCE_AUTOFIX
        try:
            code, calls = self.run_main(
                ["--dry-run", "--no-log-file"],
                settings={
                    "performance_mode": False,
                    "log_level": "WARNING",
                },
            )
            self.assertEqual(code, 0)
            self.assertFalse(config.PERFORMANCE_AUTOFIX)
            calls["setup_logging"].assert_called_once_with(False, "WARNING")
        finally:
            config.PERFORMANCE_AUTOFIX = previous

    def test_dry_run_main_touches_nothing(self):
        code, calls = self.run_main(["--dry-run", "--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["apply"].assert_not_called()
        calls["restore"].assert_not_called()
        calls["perf_apply"].assert_not_called()
        calls["perf_recover"].assert_not_called()
        calls["perf_restore"].assert_not_called()
        calls["handlers"].assert_not_called()
        registered = [call.args[0] for call in calls["register"].call_args_list]
        self.assertNotIn(entry.mouse_settings.restore, registered)
        self.assertNotIn(entry.performance.restore, registered)
        calls["inject_init"].assert_not_called()
        calls["inject_release"].assert_not_called()
        calls["discovery"].assert_called_once_with(
            48650, ["192.168.43.5"], True, config.PROTO_VERSION
        )
        calls["tray"].assert_not_called()
        calls["qr"].assert_not_called()
        self.assertTrue(calls["receiver"].call_args.kwargs["dry_run"])
        self.assertEqual(calls["banner"].call_args.args[5], ["192.168.43.5"])
        self.assertIn("tray not started (--dry-run)", calls["output"])

    def test_live_main_applies_and_restores(self):
        code, calls = self.run_main(["--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["apply"].assert_called_once_with()
        calls["restore"].assert_called_once_with()
        calls["perf_apply"].assert_called_once_with()
        calls["perf_recover"].assert_called_once_with()
        calls["perf_restore"].assert_called_once_with()
        calls["register"].assert_any_call(calls["perf_restore"])
        calls["inject_init"].assert_called_once_with()
        calls["inject_release"].assert_called_once_with()
        self.assertFalse(calls["receiver"].call_args.kwargs["dry_run"])
        calls["local_ips"].assert_called_once_with()
        calls["discovery"].assert_called_once()
        calls["tray"].assert_called_once()
        calls["qr"].assert_called_once()
        calls["tls"].assert_called_once_with()

    def test_legacy_mode_skips_tls_setup(self):
        code, calls = self.run_main(
            ["--legacy", "--pin", "111111", "--no-log-file", "--no-tray"]
        )

        self.assertEqual(code, 0)
        calls["tls"].assert_not_called()
        self.assertEqual(
            calls["receiver"].call_args.kwargs["protocol_version"],
            config.LEGACY_PROTO_VERSION,
        )
        calls["discovery"].assert_called_once_with(
            48650, ["192.168.43.5"], False, config.LEGACY_PROTO_VERSION
        )
        self.assertTrue(calls["server"].call_args.kwargs["legacy"])

    def test_tray_and_qr_start_by_default_with_the_shared_session(self):
        code, calls = self.run_main(["--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["tray"].assert_called_once()
        session = calls["tray"].call_args.kwargs["session"]
        self.assertEqual(session.pin, "111111")
        calls["server"].assert_called_once()
        self.assertIs(calls["server"].call_args.kwargs["pairing_state"], session)
        self.assertIs(calls["qr"].call_args.kwargs["session"], session)

    def test_a_paired_phone_skips_the_automatic_qr_window(self):
        session = pairing.PairingSession("111111", pairing.TokenStore())
        session.issue_token("Pixel")
        code, calls = self.run_main(["--pin", "111111", "--no-log-file"], session=session)

        self.assertEqual(code, 0)
        calls["tray"].assert_called_once()
        calls["qr"].assert_not_called()
        self.assertIn("phone is already paired", calls["output"])

    def test_no_tray_is_the_headless_switch(self):
        code, calls = self.run_main(["--no-tray", "--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        calls["tray"].assert_not_called()
        calls["qr"].assert_not_called()
        self.assertIn("tray not started (--no-tray)", calls["output"])

    def test_the_startup_line_says_both_started(self):
        code, calls = self.run_main(["--pin", "111111", "--no-log-file"])

        self.assertEqual(code, 0)
        self.assertIn("tray started; QR window opened (QR image ready)", calls["output"])


if __name__ == "__main__":
    unittest.main()
