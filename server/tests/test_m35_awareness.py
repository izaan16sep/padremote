from __future__ import annotations

import ctypes
import unittest
from unittest.mock import patch
from ctypes import wintypes

from padstudio.ui.island.coexist import conflicting_executables
from padstudio.ui.island.hotzone import hotzone_rect
from padstudio.ui.island.placement import Rect
from padstudio.ui.island.visibility import (
    HiddenReason,
    VisibilityInputs,
    VisibilityPolicy,
)
from padstudio.winapi.capture import capture_exclusion_supported, set_capture_exclusion
from padstudio.winapi.foreground import executable_matches, foreground_executable
from padstudio.winapi.privacy import PrivacyStatus, read_privacy_status
from padstudio.winapi.windows_scan import (
    GWL_EXSTYLE,
    GWL_STYLE,
    WS_EX_TOPMOST,
    WindowInfo,
    _RECT,
    list_windows,
)


class _FakeKey:
    def __init__(self, values=None, children=()):
        self.values = values or {}
        self.children = tuple(children)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _FakeWinreg:
    HKEY_CURRENT_USER = object()
    KEY_READ = 1

    def __init__(self, keys):
        self.keys = keys

    def OpenKey(self, _root, path, *_args):
        if path not in self.keys:
            raise OSError("missing key")
        return self.keys[path]

    def QueryValueEx(self, key, name):
        if name not in key.values:
            raise OSError("missing value")
        return key.values[name], 0

    def EnumKey(self, key, index):
        try:
            return key.children[index]
        except IndexError:
            raise OSError("no more keys") from None


class AwarenessTests(unittest.TestCase):
    def test_visibility_mode_and_override_matrix(self):
        modes = ("always", "auto_hide", "edge_reveal", "when_active")
        for mode in modes:
            for fullscreen in (False, True):
                for app_rule in (False, True):
                    for user_hidden in (False, True):
                        for peek in (False, True):
                            decision = VisibilityPolicy.evaluate(VisibilityInputs(
                                mode=mode,
                                fullscreen=fullscreen,
                                app_rule=app_rule,
                                user_hidden=user_hidden,
                                idle_expired=True,
                                pointer_in_hotzone=False,
                                peek_active=peek,
                            ))
                            reasons = set(decision.reasons)
                            if fullscreen:
                                self.assertIn(HiddenReason.FULLSCREEN, reasons)
                            if app_rule:
                                self.assertIn(HiddenReason.APP_RULE, reasons)
                            if user_hidden:
                                self.assertIn(HiddenReason.USER, reasons)
                            if fullscreen or app_rule or user_hidden:
                                self.assertFalse(decision.visible)
                            if not (fullscreen or app_rule or user_hidden):
                                expected = mode == "always" or (
                                    mode in {"auto_hide", "when_active"}
                                    and peek
                                )
                                self.assertEqual(decision.visible, expected)
                                if mode == "edge_reveal":
                                    self.assertIn(HiddenReason.MODE, reasons)

    def test_visibility_modes_reveal_and_pairing(self):
        self.assertTrue(VisibilityPolicy.evaluate(VisibilityInputs(
            mode="auto_hide", idle_expired=True, pointer_in_hotzone=True,
        )).visible)
        edge = VisibilityPolicy.evaluate(VisibilityInputs(
            mode="edge_reveal", pointer_in_hotzone=True, peek_active=True,
        ))
        self.assertTrue(edge.visible)
        self.assertTrue(VisibilityPolicy.evaluate(VisibilityInputs(
            mode="when_active", pairing_open=True,
        )).visible)
        self.assertFalse(VisibilityPolicy.evaluate(VisibilityInputs(
            mode="edge_reveal", pointer_in_hotzone=False, peek_active=True,
        )).visible)

    def test_foreground_executable_comparison_is_case_insensitive(self):
        self.assertTrue(executable_matches("GAME.EXE", ["game.exe"]))
        self.assertFalse(executable_matches("game.exe", ["other.exe"]))
        self.assertFalse(executable_matches(None, ["game.exe"]))

    def test_foreground_api_uses_fake_process_and_window_apis(self):
        class FakeUser32:
            def GetForegroundWindow(self):
                return 9

            def GetWindowThreadProcessId(self, _hwnd, pid_pointer):
                ctypes.cast(
                    pid_pointer, ctypes.POINTER(wintypes.DWORD),
                ).contents.value = 123
                return 1

        class FakeKernel32:
            def OpenProcess(self, _access, _inherit, pid):
                self.pid = pid
                return 42

            def QueryFullProcessImageNameW(self, _handle, _flags, buffer, _size):
                buffer.value = r"C:\Games\game.exe"
                return True

            def CloseHandle(self, _handle):
                return True

        with patch("padstudio.winapi.foreground.sys.platform", "win32"):
            result = foreground_executable(FakeUser32(), FakeKernel32())
        self.assertEqual(result, "game.exe")

    def test_window_scan_uses_fake_metadata_without_reading_titles(self):
        class FakeUser32:
            def EnumWindows(self, callback, parameter):
                callback(77, parameter)
                return True

            def IsWindowVisible(self, _hwnd):
                return True

            def GetWindowRect(self, _hwnd, rect_pointer):
                rect = ctypes.cast(
                    rect_pointer, ctypes.POINTER(_RECT),
                ).contents
                rect.left, rect.top, rect.right, rect.bottom = 10, 20, 210, 80
                return True

            def GetWindowThreadProcessId(self, _hwnd, pid_pointer):
                ctypes.cast(
                    pid_pointer, ctypes.POINTER(wintypes.DWORD),
                ).contents.value = 123
                return 1

            def GetWindowLongPtrW(self, _hwnd, index):
                return WS_EX_TOPMOST if index == GWL_EXSTYLE else 0

            def GetWindow(self, _hwnd, _command):
                return 0

        windows = list_windows(
            user32=FakeUser32(),
            executable_resolver=lambda _pid: "OtherIsland.exe",
        )
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0].executable, "OtherIsland.exe")
        self.assertEqual(windows[0].rect, Rect(10, 20, 200, 60))

    def test_capture_exclusion_build_fallback(self):
        self.assertFalse(capture_exclusion_supported(17763))
        self.assertTrue(capture_exclusion_supported(19041))
        self.assertTrue(capture_exclusion_supported(22621))
        calls = []

        class FakeUser32:
            def SetWindowDisplayAffinity(self, hwnd, affinity):
                calls.append((hwnd, affinity))
                return True

        self.assertFalse(set_capture_exclusion(
            3, True, build=17763, user32=FakeUser32(),
        ))
        self.assertTrue(set_capture_exclusion(
            3, True, build=19041, user32=FakeUser32(),
        ))
        self.assertEqual(calls, [(3, 0x11)])

    def test_privacy_parser_handles_active_stopped_missing_and_malformed(self):
        base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
        registry = _FakeWinreg({
            base + r"\webcam": _FakeKey({
                "LastUsedTimeStart": 100,
                "LastUsedTimeStop": 99,
            }),
            base + r"\microphone": _FakeKey({
                "LastUsedTimeStart": "bad",
                "LastUsedTimeStop": 0,
            }),
        })
        self.assertEqual(
            read_privacy_status(winreg_module=registry, build=19045),
            PrivacyStatus(True, True, False),
        )
        stopped_recording = _FakeWinreg({
            base + r"\microphone": _FakeKey({
                "LastUsedTimeStart": 1,
                "LastUsedTimeStop": 0,
            }),
        })
        self.assertEqual(
            read_privacy_status(
                winreg_module=stopped_recording, build=19045,
            ),
            PrivacyStatus(True, False, True),
        )
        missing = read_privacy_status(
            winreg_module=_FakeWinreg({}), build=19045,
        )
        self.assertFalse(missing.available)
        stopped = _FakeWinreg({
            base + r"\webcam": _FakeKey({
                "LastUsedTimeStart": 10,
                "LastUsedTimeStop": 10,
            }),
        })
        result = read_privacy_status(winreg_module=stopped, build=19045)
        self.assertTrue(result.available)
        self.assertFalse(result.camera)

    def test_hotzone_geometry_is_one_device_independent_dp_thick(self):
        island = Rect(400, 40, 232, 36)
        screen = Rect(0, 0, 1200, 800)
        self.assertEqual(
            hotzone_rect("top", island, screen, 280),
            Rect(376, 0, 280, 1),
        )
        self.assertEqual(
            hotzone_rect("right", island, screen, 280, scale=1.5),
            Rect(1198, -82, 2, 280),
        )

    def test_coexist_filters_lookalikes_and_deduplicates_names(self):
        compact = Rect(100, 100, 232, 36)
        target = Rect(84, 84, 264, 68)
        valid = WindowInfo(
            10, 20, "OtherIsland.exe", target, True, False, True,
            False, False, False,
        )
        lookalike = WindowInfo(
            11, 21, "Captioned.exe", target, True, True, True,
            False, False, False,
        )
        duplicate = WindowInfo(
            12, 22, "otherisland.EXE", target, True, False, True,
            False, False, False,
        )
        self.assertEqual(
            conflicting_executables(
                [valid, lookalike, duplicate],
                compact,
                current_pid=1,
            ),
            ("OtherIsland.exe",),
        )
        self.assertEqual(
            conflicting_executables([valid], compact, ["otherisland.exe"]),
            (),
        )


if __name__ == "__main__":
    unittest.main()
