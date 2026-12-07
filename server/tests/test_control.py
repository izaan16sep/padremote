"""Pure helpers on the control channel: peer policy and PIN checks."""

from __future__ import annotations

import unittest

from padserver import control, pairing


class LanPolicyTests(unittest.TestCase):
    def test_accepts_private_ranges(self):
        for ip in ("10.0.0.5", "172.16.4.7", "172.31.255.254", "192.168.1.42"):
            with self.subTest(ip=ip):
                self.assertTrue(control.is_lan_peer(ip))

    def test_private_lan_excludes_loopback(self):
        # M2 prints only private LAN addresses for the phone to type (no 127.x hint).
        self.assertTrue(control.is_private_lan("192.168.43.5"))
        self.assertFalse(control.is_private_lan("127.0.0.1"))
        self.assertFalse(control.is_private_lan("8.8.8.8"))
        self.assertFalse(control.is_private_lan(""))

    def test_accepts_loopback_for_the_local_test(self):
        self.assertTrue(control.is_lan_peer("127.0.0.1"))
        self.assertTrue(control.is_lan_peer("::1"))

    def test_refuses_public_addresses(self):
        for ip in ("8.8.8.8", "1.1.1.1", "203.0.113.9"):
            with self.subTest(ip=ip):
                self.assertFalse(control.is_lan_peer(ip))

    def test_refuses_rubbish(self):
        self.assertFalse(control.is_lan_peer(""))
        self.assertFalse(control.is_lan_peer("not-an-ip"))


class PinTests(unittest.TestCase):
    def test_generated_pin_shape(self):
        for _ in range(50):
            pin = pairing.new_pin()
            self.assertEqual(len(pin), 6)
            self.assertTrue(pin.isdigit())

    def test_check_pin(self):
        self.assertTrue(pairing.check_pin("123456", "123456"))
        self.assertTrue(pairing.check_pin("123456", " 123456 "))
        self.assertFalse(pairing.check_pin("123456", "123457"))
        self.assertFalse(pairing.check_pin("123456", None))
        self.assertFalse(pairing.check_pin("123456", 123456))


if __name__ == "__main__":
    unittest.main()
