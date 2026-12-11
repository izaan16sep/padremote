from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from ctypes import wintypes


@dataclass(frozen=True)
class Monitor:
    id: int
    name: str
    width: int
    height: int
    scale: float
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0


def select_monitor(monitors: list[Monitor], number: int) -> Monitor | None:
    if number < 1:
        return None
    index = number - 1
    return monitors[index] if index < len(monitors) else None


class _RECT(ctypes.Structure):
    _fields_ = (
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    )


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    )


def get_monitors(user32=None) -> list[Monitor]:
    if sys.platform != "win32" and user32 is None:
        raise RuntimeError("Monitor enumeration requires Windows")
    api = user32 or ctypes.WinDLL("user32", use_last_error=True)
    callback_factory = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    callback_type = callback_factory(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
        ctypes.POINTER(_RECT), wintypes.LPARAM,
    )
    api.GetMonitorInfoW.argtypes = (
        wintypes.HMONITOR, ctypes.POINTER(_MONITORINFOEXW),
    )
    api.GetMonitorInfoW.restype = wintypes.BOOL
    api.EnumDisplayMonitors.argtypes = (
        wintypes.HDC, ctypes.POINTER(_RECT), callback_type, wintypes.LPARAM,
    )
    api.EnumDisplayMonitors.restype = wintypes.BOOL
    monitors: list[Monitor] = []

    def visit(handle, _dc, _rect, _data):
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if not api.GetMonitorInfoW(handle, ctypes.byref(info)):
            return True
        rect = info.rcMonitor
        monitors.append(Monitor(
            id=len(monitors) + 1,
            name=info.szDevice,
            width=rect.right - rect.left,
            height=rect.bottom - rect.top,
            scale=1.0,
            left=rect.left,
            top=rect.top,
            right=rect.right,
            bottom=rect.bottom,
        ))
        return True

    callback = callback_type(visit)
    if not api.EnumDisplayMonitors(None, None, callback, 0):
        raise OSError("Could not enumerate Windows monitors")
    return monitors


def center_cursor(number: int, user32=None) -> bool:
    if sys.platform != "win32" and user32 is None:
        raise RuntimeError("Cursor positioning requires Windows")
    api = user32 or ctypes.WinDLL("user32", use_last_error=True)
    api.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
    api.SetCursorPos.restype = wintypes.BOOL
    monitor = select_monitor(get_monitors(api), number)
    if monitor is None:
        return False
    x = monitor.left + monitor.width // 2
    y = monitor.top + monitor.height // 2
    if not api.SetCursorPos(x, y):
        raise OSError("Could not move the cursor to the selected monitor")
    return True
