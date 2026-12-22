"""M7 tray, QR window text and discovery notes (no real window, registry or network)."""

from __future__ import annotations

import sys
import threading
import types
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


class PairingWindowTests(unittest.TestCase):
    def test_a_missing_tkinter_reports_why_and_prints_the_details(self):
        info = pairing.PairingInfo("192.168.43.5", 48650, PIN, "My PC")
        output = []
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            with mock.patch("builtins.print", side_effect=lambda *a, **k: output.append(" ".join(map(str, a)))):
                status = qrwindow.show_pairing_window(info)

        self.assertFalse(status.started)
        self.assertIn("tkinter is missing", status.detail)
        text = "\n".join(output)
        self.assertIn("192.168.43.5", text)
        self.assertIn(PIN, text)

    def test_the_pairing_info_is_the_first_lan_ip_and_the_shared_pin(self):
        session = pairing.PairingSession(PIN, pairing.TokenStore())
        info = tray.pairing_info(session, 48650, ["192.168.43.5", "10.0.0.7"])

        self.assertEqual(info.host, "192.168.43.5")
        self.assertEqual(info.port, 48650)
        self.assertEqual(info.pin, PIN)


class FakeMenuItem:
    def __init__(self, text, action=None, default=False, checked=None):
        self.text = text
        self.action = action
        self.default = default
        self.checked = checked


class FakeMenu:
    SEPARATOR = object()

    def __init__(self, *items):
        self.items = items


class FakeIcon:
    last = None

    def __init__(self, name, image, title, menu):
        self.name = name
        self.image = image
        self.title = title
        self.menu = menu
        self.visible = False
        FakeIcon.last = self

    def run(self, setup=None):
        if setup is not None:
            setup(self)
        return

    def stop(self):
        pass

    def update_menu(self):
        pass


class TrayTests(unittest.TestCase):
    def test_missing_pystray_says_how_to_install_it(self):
        session = pairing.PairingSession(PIN, pairing.TokenStore())
        with mock.patch.dict(sys.modules, {"pystray": None}):
            status = tray.start(session, 48650, ["192.168.43.5"], [], threading.Event())

        self.assertFalse(status.started)
        self.assertIn("pip install pystray pillow", status.detail)

    def test_the_icon_has_pair_forget_autostart_and_quit(self):
        pystray = types.ModuleType("pystray")
        pystray.Menu = FakeMenu
        pystray.MenuItem = FakeMenuItem
        pystray.Icon = FakeIcon
        pil = types.ModuleType("PIL")
        pil.Image = types.SimpleNamespace(new=lambda *a, **k: object())
        pil.ImageDraw = types.SimpleNamespace(
            Draw=lambda image: types.SimpleNamespace(
                rounded_rectangle=lambda *a, **k: None,
                ellipse=lambda *a, **k: None,
            )
        )

        session = pairing.PairingSession(PIN, pairing.TokenStore())
        with mock.patch.dict(sys.modules, {"pystray": pystray, "PIL": pil}):
            status = tray.start(session, 48650, ["192.168.43.5"], [], threading.Event())

        self.assertTrue(status.started)
        labels = [item.text for item in FakeIcon.last.menu.items if hasattr(item, "text")]
        self.assertEqual(
            labels,
            [
                "Pair phone",
                "Open padstudio",
                "Show Island",
                "Reset Island position",
                "Forget all phones",
                "Start with Windows",
                "Quit",
            ],
        )
        self.assertTrue(FakeIcon.last.menu.items[0].default)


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
