"""Windows input injection through ctypes SendInput (Rule 4).

No pyautogui, no pynput, no sleeps: one reusable INPUT struct, mutated per call.
M1 covers the pointer path (relative MOVE and both wheel axes). Buttons, keys and
Unicode text are added by M4/M5.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

_IS_WINDOWS = sys.platform == "win32"

# --- SendInput constants (winuser.h) ---
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTUP = 0x0008
MOUSEEVENTF_MIDDLEUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
EXPECTED_INPUT_SIZE = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28

_ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class _INPUTUNION(ctypes.Union):
    _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))


class INPUT(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("union", _INPUTUNION))


_user32 = None
_send_input = None
_input = INPUT()
_ready = False


def init() -> None:
    """Load the DLLs, raise priority to ABOVE_NORMAL and set 1 ms timer resolution."""
    global _user32, _send_input, _ready

    if not _IS_WINDOWS:
        raise RuntimeError("inject.py needs Windows (PLAN.md assumption A1)")

    size = ctypes.sizeof(INPUT)
    if size != EXPECTED_INPUT_SIZE:
        raise RuntimeError(f"INPUT is {size} bytes, expected {EXPECTED_INPUT_SIZE}")

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _send_input = _user32.SendInput
    _send_input.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    _send_input.restype = wintypes.UINT

    _input.type = INPUT_MOUSE

    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), ABOVE_NORMAL_PRIORITY_CLASS)
    _ready = True


def move(dx: int, dy: int) -> bool:
    """Relative pointer move; Windows adds its own pointer speed on top."""
    if dx == 0 and dy == 0:
        return False
    mi = _input.union.mi
    mi.dx = dx
    mi.dy = dy
    mi.mouseData = 0
    mi.dwFlags = MOUSEEVENTF_MOVE
    mi.time = 0
    return _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT)) == 1


def wheel(vertical: int = 0, horizontal: int = 0) -> bool:
    """Signed wheel deltas, 1/120 notch units. Positive = up / right."""
    mi = _input.union.mi
    mi.dx = 0
    mi.dy = 0
    mi.time = 0
    sent = False

    if vertical:
        mi.mouseData = vertical & 0xFFFFFFFF
        mi.dwFlags = MOUSEEVENTF_WHEEL
        sent = _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT)) == 1 or sent

    if horizontal:
        mi.mouseData = horizontal & 0xFFFFFFFF
        mi.dwFlags = MOUSEEVENTF_HWHEEL
        sent = _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT)) == 1 or sent

    mi.dwFlags = 0
    mi.mouseData = 0
    return sent


def release_all() -> None:
    """Safety (Section 4.2): let go of every button the phone may still be holding.

    Called on a real disconnect or heartbeat timeout. Releasing an unheld button is
    harmless. There is no key-down path yet; keys join here in M4/M5.
    """
    if not _IS_WINDOWS or not _ready:
        return

    mi = _input.union.mi
    mi.dx = 0
    mi.dy = 0
    mi.mouseData = 0
    mi.time = 0
    for flag in (MOUSEEVENTF_LEFTUP, MOUSEEVENTF_RIGHTUP, MOUSEEVENTF_MIDDLEUP):
        mi.dwFlags = flag
        _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT))
    mi.dwFlags = 0


def shutdown() -> None:
    global _ready
    if _IS_WINDOWS and _ready:
        ctypes.WinDLL("winmm").timeEndPeriod(1)
    _ready = False
