"""M4 button injection: Windows flags, press/release and the release_all safety net."""

from __future__ import annotations

import unittest
from unittest import mock

from padserver import inject


class FakeSendInput:
    """Captures dwFlags at the moment SendInput would be called."""

    def __init__(self) -> None:
        self.flags: list[int] = []

    def __call__(self, count, pointer, size) -> int:  # noqa: ARG002 - ctypes signature
        self.flags.append(inject._input.union.mi.dwFlags)
        return 1


class ButtonFlagTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeSendInput()
        for patch in (
            mock.patch.object(inject, "_IS_WINDOWS", True),
            mock.patch.object(inject, "_ready", True),
            mock.patch.object(inject, "_send_input", self.fake),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_windows_flags_are_the_documented_values(self):
        # The C-13 release_all used 0x0008 for RIGHTUP, which is actually RIGHTDOWN.
        self.assertEqual(inject.MOUSEEVENTF_LEFTDOWN, 0x0002)
        self.assertEqual(inject.MOUSEEVENTF_LEFTUP, 0x0004)
        self.assertEqual(inject.MOUSEEVENTF_RIGHTDOWN, 0x0008)
        self.assertEqual(inject.MOUSEEVENTF_RIGHTUP, 0x0010)
        self.assertEqual(inject.MOUSEEVENTF_MIDDLEDOWN, 0x0020)
        self.assertEqual(inject.MOUSEEVENTF_MIDDLEUP, 0x0040)

    def test_button_presses_and_releases_each_button(self):
        inject.button("l", True)
        inject.button("l", False)
        inject.button("r", True)
        inject.button("r", False)
        inject.button("m", True)
        inject.button("m", False)

        self.assertEqual(
            self.fake.flags,
            [
                inject.MOUSEEVENTF_LEFTDOWN,
                inject.MOUSEEVENTF_LEFTUP,
                inject.MOUSEEVENTF_RIGHTDOWN,
                inject.MOUSEEVENTF_RIGHTUP,
                inject.MOUSEEVENTF_MIDDLEDOWN,
                inject.MOUSEEVENTF_MIDDLEUP,
            ],
        )

    def test_unknown_button_is_ignored(self):
        self.assertFalse(inject.button("x", True))
        self.assertEqual(self.fake.flags, [])

    def test_release_all_releases_all_three_buttons(self):
        inject.release_all()

        self.assertEqual(
            self.fake.flags,
            [
                inject.MOUSEEVENTF_LEFTUP,
                inject.MOUSEEVENTF_RIGHTUP,
                inject.MOUSEEVENTF_MIDDLEUP,
            ],
        )


class NotReadyTests(unittest.TestCase):
    def test_button_does_nothing_when_injection_is_not_initialised(self):
        with mock.patch.object(inject, "_IS_WINDOWS", True), \
                mock.patch.object(inject, "_ready", False), \
                mock.patch.object(inject, "_send_input") as send:
            self.assertFalse(inject.button("l", True))
            self.assertFalse(inject.button("l", False))
        send.assert_not_called()


class ShutdownTests(unittest.TestCase):
    def test_shutdown_releases_buttons_before_disabling(self):
        with mock.patch.object(inject, "_IS_WINDOWS", True), \
                mock.patch.object(inject, "_ready", True), \
                mock.patch.object(inject, "release_all") as release, \
                mock.patch.object(inject.ctypes, "WinDLL", create=True) as win_dll:
            inject.shutdown()

        release.assert_called_once_with()
        win_dll.assert_called_once_with("winmm")


if __name__ == "__main__":
    unittest.main()
