"""M7 tray, QR window text and discovery notes (no real window, registry or network)."""

from __future__ import annotations

import sys
import unittest
from unittest import mock

from padserver import config, discovery, pairing, qrwindow, tray

PIN = "123456"


class PlainTextTests(unittest.TestCase):
    def test_the_window_text_has_the_ip_the_port_and_the_pin(self):
        info = pairing.PairingInfo("192.168.43.5", 48650, PIN, "My PC")
        text = qrwindow.plain_text(info, ["firewall: run netsh ..."])
        self.assertIn("My PC", text)
        self.assertIn("192.168.43.5", text)
        self.assertIn("48650", text)
        self.assertIn(PIN, text)
        self.assertIn("firewall: run netsh", text)

    def test_a_missing_ip_is_said_in_words(self):
        info = pairing.PairingInfo("", 48650, PIN, "My PC")
        self.assertIn("not found - run ipconfig", qrwindow.plain_text(info))


class DiscoveryTests(unittest.TestCase):
    def test_zeroconf_missing_is_a_note_not_an_error(self):
        service = discovery.Discovery(port=48650, addresses=["192.168.43.5"])
        with mock.patch.dict(sys.modules, {"zeroconf": None}):
            notes = service.start()
        self.assertFalse(service.started)
        self.assertEqual(len(notes), 1)
        self.assertIn("pip install zeroconf", notes[0])

    def test_no_lan_address_means_no_advertisement(self):
        service = discovery.Discovery(port=48650, addresses=[])
        with mock.patch.dict(sys.modules, {"zeroconf": None}):
            notes = service.start()
        self.assertIn("no private LAN address", notes[0])

    def test_the_mdns_name_has_no_dots_or_spaces(self):
        self.assertEqual(discovery._safe_name("My Laptop (home)"), "My-Laptop--home")
        self.assertEqual(discovery._safe_name(""), "PadRemote-PC")
        self.assertLessEqual(len(discovery._safe_name("x" * 200)), 63)


class AutostartCommandTests(unittest.TestCase):
    def test_the_command_starts_this_server_with_the_tray(self):
        command = tray.autostart_command()
        self.assertIn("--tray", command)
        self.assertIn("padserver.__main__", command)
        self.assertIn("sys.path.insert", command)

    def test_a_frozen_executable_starts_itself_with_the_tray(self):
        executable = r"C:\PadRemote\PadRemote.exe"
        with (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(sys, "executable", executable),
        ):
            command = tray.autostart_command()
        self.assertIn("PadRemote.exe", command)
        self.assertIn("--tray", command)
        self.assertNotIn("padserver.__main__", command)


if __name__ == "__main__":
    unittest.main()
