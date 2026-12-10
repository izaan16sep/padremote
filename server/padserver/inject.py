"""Windows input injection through ctypes SendInput (Rule 4).

No pyautogui, no pynput, no sleeps: one reusable INPUT struct, mutated per call.
M1 covers the pointer path (relative MOVE and both wheel axes), M4 the mouse buttons
and M5 the keyboard: named key down/up, a tap with modifiers, and Unicode text
(KEYEVENTF_UNICODE, so Urdu and emoji type correctly).
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Sequence
from ctypes import wintypes

_IS_WINDOWS = sys.platform == "win32"

# --- SendInput constants (winuser.h) ---
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
EXPECTED_INPUT_SIZE = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28

# --- Keyboard constants (winuser.h, M5) ---
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

# Names the phone may send (Section 4.2 `key`, Section 7.1 special-keys bar).
VK_NAMES: dict[str, int] = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "capslock": 0x14,
    "escape": 0x1B,
    "esc": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "win": 0x5B,
    "lwin": 0x5B,
}
VK_NAMES.update({chr(code): ord(chr(code).upper()) for code in range(ord("a"), ord("z") + 1)})
VK_NAMES.update({digit: ord(digit) for digit in "0123456789"})
VK_NAMES.update({f"f{n}": 0x6F + n for n in range(1, 13)})
VK_NAMES.update({"=": 0xBB, "-": 0xBD})

# Arrow keys, Delete and the paging keys are "extended" on a real keyboard.
EXTENDED_KEYS = frozenset(
    {"left", "right", "up", "down", "insert", "delete", "del", "home", "end", "pageup", "pagedown"}
)
MODIFIER_KEYS = frozenset({"ctrl", "control", "alt", "shift", "win", "lwin"})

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
# M5: keys the phone still holds down, so release_all() can let go of them too.
_held_keys: set[str] = set()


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
    _held_keys.clear()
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


_BUTTON_FLAGS = {
    "l": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "r": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "m": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def button(name: str, down: bool) -> bool:
    """Press or release a mouse button (M4). Releasing an unheld button is harmless."""
    if not _IS_WINDOWS or not _ready:
        return False
    pair = _BUTTON_FLAGS.get(name)
    if pair is None:
        return False

    mi = _input.union.mi
    mi.dx = 0
    mi.dy = 0
    mi.mouseData = 0
    mi.time = 0
    mi.dwFlags = pair[0] if down else pair[1]
    sent = _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT)) == 1
    mi.dwFlags = 0
    return sent


def _send_key_event(vk: int, scan: int, flags: int) -> bool:
    """One KEYBDINPUT. The shared INPUT struct is switched to keyboard and back."""
    ki = _input.union.ki
    ki.wVk = vk
    ki.wScan = scan
    ki.dwFlags = flags
    ki.time = 0
    _input.type = INPUT_KEYBOARD
    sent = _send_input(1, ctypes.byref(_input), ctypes.sizeof(INPUT)) == 1
    _input.type = INPUT_MOUSE
    return sent


def key(name: str, down: bool) -> bool:
    """Press or release one named key (M5). Unknown names are ignored, never fatal."""
    if not _IS_WINDOWS or not _ready:
        return False
    if name not in VK_NAMES:
        return False

    flags = 0 if down else KEYEVENTF_KEYUP
    if name in EXTENDED_KEYS:
        flags |= KEYEVENTF_EXTENDEDKEY
    if not _send_key_event(VK_NAMES[name], 0, flags):
        return False
    if down:
        _held_keys.add(name)
    else:
        _held_keys.discard(name)
    return True


def key_tap(name: str, mods: Sequence[object] | None = None) -> bool:
    """One key press and release, with any modifiers held around it (Ctrl+C, Ctrl+V).

    A modifier the phone already holds (the Ctrl button in the special-keys bar) is left
    held: only the modifiers this call pressed are released again.
    """
    if not _IS_WINDOWS or not _ready or name not in VK_NAMES:
        return False

    pressed: list[str] = []
    for mod in mods or ():
        if isinstance(mod, str) and mod in MODIFIER_KEYS and mod not in _held_keys:
            if key(mod, True):
                pressed.append(mod)

    down_ok = key(name, True)
    up_ok = key(name, False)
    for mod in reversed(pressed):
        key(mod, False)
    return down_ok and up_ok


def text(value: object) -> bool:
    """Type any Unicode text as KEYEVENTF_UNICODE input (Section 5.6).

    The string is encoded to UTF-16 so an emoji or another astral character arrives as its
    two code units, which is what Windows expects. Nothing is ever logged.
    """
    if not _IS_WINDOWS or not _ready or not isinstance(value, str) or not value:
        return False

    units = value.encode("utf-16-le")
    sent = False
    for index in range(0, len(units), 2):
        unit = units[index] | (units[index + 1] << 8)
        down_ok = _send_key_event(0, unit, KEYEVENTF_UNICODE)
        up_ok = _send_key_event(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)
        sent = (down_ok and up_ok) or sent
    return sent


def release_all() -> None:
    """Safety (Section 4.2, M4/M5): let go of every button and key the phone may hold.

    Called on a real disconnect, a heartbeat timeout and server shutdown, and once at
    startup to repair a previous hard kill. Releasing an unheld key or button is harmless.
    """
    if not _IS_WINDOWS or not _ready:
        return

    for name in sorted(_held_keys):
        key(name, False)
    _held_keys.clear()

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
        release_all()
        ctypes.WinDLL("winmm").timeEndPeriod(1)
    _ready = False
