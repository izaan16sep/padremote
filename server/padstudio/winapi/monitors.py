from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from ctypes import wintypes

from ..ui.island.placement import Rect, Screen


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


def screen_descriptors(application) -> list[Screen]:
    """Read Qt screen metadata through this adapter so it can be faked."""
    screens = application.screens()
    primary = application.primaryScreen()
    result = []
    for screen in screens:
        geometry = screen.geometry()
        work_area = screen.availableGeometry()
        result.append(Screen(
            name=screen.name(),
            serial=screen.serialNumber(),
            model=screen.model(),
            geometry=Rect(
                geometry.x(), geometry.y(),
                geometry.width(), geometry.height(),
            ),
            work_area=Rect(
                work_area.x(), work_area.y(),
                work_area.width(), work_area.height(),
            ),
            scale=float(screen.devicePixelRatio()),
            primary=screen is primary,
        ))
    return result


class ScreenWatcher:
    def __init__(self, application, callback) -> None:
        self.application = application
        self.callback = callback
        self._connections = []
        self._screen_connections = {}
        self._connect(application.screenAdded, self._screen_added)
        self._connect(application.screenRemoved, self._screen_removed)
        self._connect(application.primaryScreenChanged, self._changed)
        for screen in application.screens():
            self._bind_screen(screen)

    def stop(self) -> None:
        for signal, slot in self._connections:
            signal.disconnect(slot)
        self._connections.clear()
        for screen in tuple(self._screen_connections):
            self._unbind_screen(screen)

    def _connect(self, signal, slot) -> None:
        signal.connect(slot)
        self._connections.append((signal, slot))

    def _bind_screen(self, screen) -> None:
        if screen in self._screen_connections:
            return
        connections = []
        for name in ("geometryChanged", "availableGeometryChanged"):
            signal = getattr(screen, name, None)
            if signal is not None:
                signal.connect(self._changed)
                connections.append((signal, self._changed))
        self._screen_connections[screen] = connections

    def _unbind_screen(self, screen) -> None:
        for signal, slot in self._screen_connections.pop(screen, ()):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _screen_added(self, screen) -> None:
        self._bind_screen(screen)
        self._changed()

    def _screen_removed(self, screen) -> None:
        self._unbind_screen(screen)
        self._changed()

    def _changed(self, *_args) -> None:
        self.callback()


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
