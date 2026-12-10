"""M5 keyboard injection: virtual-key names, down/up flags, Unicode text and release_all."""

from __future__ import annotations

import unittest
from unittest import mock

from padserver import inject


class FakeSendInput:
    """Records the INPUT struct at the moment SendInput would be called."""

    def __init__(self) -> None:
        self.types: list[int] = []
        self.keys: list[tuple[int, int, int]] = []
        self.mouse_flags: list[int] = []

    def __call__(self, count, pointer, size) -> int:  # noqa: ARG002 - ctypes signature
        current = inject._input
        self.types.append(current.type)
        if current.type == inject.INPUT_KEYBOARD:
            ki = current.union.ki
            self.keys.append((ki.wVk, ki.wScan, ki.dwFlags))
        else:
            self.mouse_flags.append(current.union.mi.dwFlags)
        return 1


class KeyboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeSendInput()
        for patch in (
            mock.patch.object(inject, "_IS_WINDOWS", True),
            mock.patch.object(inject, "_ready", True),
            mock.patch.object(inject, "_send_input", self.fake),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        inject._held_keys.clear()
        self.addCleanup(inject._held_keys.clear)

    def test_key_names_map_to_the_documented_virtual_keys(self):
        expected = {
            "escape": 0x1B,
            "tab": 0x09,
            "enter": 0x0D,
            "backspace": 0x08,
            "delete": 0x2E,
            "left": 0x25,
            "up": 0x26,
            "right": 0x27,
            "down": 0x28,
            "ctrl": 0x11,
            "alt": 0x12,
            "shift": 0x10,
            "win": 0x5B,
            "a": 0x41,
            "z": 0x5A,
            "0": 0x30,
            "f5": 0x74,
            "=": 0xBB,
            "-": 0xBD,
        }
        for name, vk in expected.items():
            with self.subTest(name=name):
                self.assertEqual(inject.VK_NAMES[name], vk)

    def test_key_down_and_up_set_the_right_flags(self):
        self.assertTrue(inject.key("ctrl", True))
        self.assertTrue(inject.key("ctrl", False))

        self.assertEqual(
            self.fake.keys,
            [(0x11, 0, 0), (0x11, 0, inject.KEYEVENTF_KEYUP)],
        )
        # The shared INPUT struct is back in mouse mode for the next packet.
        self.assertEqual(inject._input.type, inject.INPUT_MOUSE)

    def test_arrow_keys_are_marked_extended(self):
        inject.key("left", True)

        vk, _, flags = self.fake.keys[0]
        self.assertEqual(vk, 0x25)
        self.assertEqual(flags, inject.KEYEVENTF_EXTENDEDKEY)

    def test_unknown_key_is_ignored(self):
        self.assertFalse(inject.key("teleport", True))
        self.assertEqual(self.fake.keys, [])

    def test_key_tap_holds_and_releases_its_modifiers(self):
        self.assertTrue(inject.key_tap("c", ["ctrl"]))

        self.assertEqual(
            self.fake.keys,
            [
                (0x11, 0, 0),                                # ctrl down
                (0x43, 0, 0),                                # c down
                (0x43, 0, inject.KEYEVENTF_KEYUP),           # c up
                (0x11, 0, inject.KEYEVENTF_KEYUP),           # ctrl up
            ],
        )
        self.assertEqual(inject._held_keys, set())

    def test_key_tap_leaves_a_modifier_the_user_already_holds(self):
        inject.key("ctrl", True)
        self.fake.keys.clear()

        inject.key_tap("v", ["ctrl"])

        self.assertEqual(
            self.fake.keys,
            [(0x56, 0, 0), (0x56, 0, inject.KEYEVENTF_KEYUP)],
        )
        self.assertEqual(inject._held_keys, {"ctrl"})

    def test_key_tap_with_an_unknown_modifier_still_taps(self):
        inject.key_tap("enter", ["hyper"])
        self.assertEqual(self.fake.keys[0], (0x0D, 0, 0))

    def test_key_tap_ignores_a_normal_key_named_as_a_modifier(self):
        inject.key_tap("enter", ["a"])
        self.assertEqual(self.fake.keys, [(0x0D, 0, 0), (0x0D, 0, inject.KEYEVENTF_KEYUP)])

    def test_text_uses_unicode_events_for_plain_ascii(self):
        self.assertTrue(inject.text("a"))

        self.assertEqual(
            self.fake.keys,
            [
                (0, 0x61, inject.KEYEVENTF_UNICODE),
                (0, 0x61, inject.KEYEVENTF_UNICODE | inject.KEYEVENTF_KEYUP),
            ],
        )

    def test_text_sends_an_emoji_as_its_two_utf16_units(self):
        inject.text("\U0001F600")   # U+1F600 = D83D DE00

        scans = [(scan, flags & inject.KEYEVENTF_KEYUP) for _, scan, flags in self.fake.keys]
        self.assertEqual(
            scans,
            [
                (0xD83D, 0),
                (0xD83D, inject.KEYEVENTF_KEYUP),
                (0xDE00, 0),
                (0xDE00, inject.KEYEVENTF_KEYUP),
            ],
        )

    def test_text_accepts_urdu(self):
        import_string = "\u0679"   # ٹ
        self.assertTrue(inject.text(import_string))
        self.assertEqual(self.fake.keys[0][1], 0x0679)

    def test_empty_or_non_string_text_sends_nothing(self):
        self.assertFalse(inject.text(""))
        self.assertFalse(inject.text(None))
        self.assertFalse(inject.text(42))
        self.assertEqual(self.fake.keys, [])

    def test_release_all_releases_held_keys_before_the_buttons(self):
        inject.key("ctrl", True)
        inject.key("shift", True)
        self.fake.keys.clear()
        self.fake.mouse_flags.clear()

        inject.release_all()

        self.assertEqual(
            self.fake.keys,
            [
                (0x11, 0, inject.KEYEVENTF_KEYUP),
                (0x10, 0, inject.KEYEVENTF_KEYUP),
            ],
        )
        self.assertEqual(
            self.fake.mouse_flags,
            [
                inject.MOUSEEVENTF_LEFTUP,
                inject.MOUSEEVENTF_RIGHTUP,
                inject.MOUSEEVENTF_MIDDLEUP,
            ],
        )
        self.assertEqual(inject._held_keys, set())

    def test_release_all_without_keys_still_releases_the_buttons(self):
        inject.release_all()
        self.assertEqual(self.fake.keys, [])
        self.assertEqual(len(self.fake.mouse_flags), 3)


class NotReadyKeyboardTests(unittest.TestCase):
    def test_nothing_is_sent_when_injection_is_not_initialised(self):
        with mock.patch.object(inject, "_IS_WINDOWS", True), \
                mock.patch.object(inject, "_ready", False), \
                mock.patch.object(inject, "_send_input") as send:
            self.assertFalse(inject.key("enter", True))
            self.assertFalse(inject.key_tap("enter"))
            self.assertFalse(inject.text("hi"))
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
