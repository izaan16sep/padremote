from __future__ import annotations

import ctypes
import json
import sys
from pathlib import Path
from ctypes import wintypes

from .monitors import _MONITORINFOEXW, _RECT

SWP_NOACTIVATE = 0x0010
SWP_NOZORDER = 0x0004
MONITOR_DEFAULTTONEAREST = 2
_LAYOUTS = {
    "left_half": (0, 0, 2, 1),
    "right_half": (1, 0, 2, 1),
    "left_third": (0, 0, 3, 1),
    "center_third": (1, 0, 3, 1),
    "right_third": (2, 0, 3, 1),
    "top_left": (0, 0, 2, 2),
    "top_right": (1, 0, 2, 2),
    "bottom_left": (0, 1, 2, 2),
    "bottom_right": (1, 1, 2, 2),
}


def tile_rect(
    work_area: tuple[int, int, int, int],
    layout: str,
) -> tuple[int, int, int, int] | None:
    if layout not in _LAYOUTS:
        return None
    left, top, right, bottom = work_area
    if right <= left or bottom <= top:
        return None
    column, row, columns, rows = _LAYOUTS[layout]
    width = right - left
    height = bottom - top
    x1 = left + width * column // columns
    x2 = left + width * (column + 1) // columns
    y1 = top + height * row // rows
    y2 = top + height * (row + 1) // rows
    return x1, y1, x2 - x1, y2 - y1


def _api():
    if sys.platform != "win32":
        raise RuntimeError("Window layout control requires Windows")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = (
        wintypes.HWND, wintypes.LPWSTR, ctypes.c_int,
    )
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = (
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
    )
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(_RECT))
    user32.GetWindowRect.restype = wintypes.BOOL
    callback_factory = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    user32.EnumWindows.argtypes = (callback_factory(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM)
    user32.EnumWindows.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = (
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    )
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.GetForegroundWindow.argtypes = ()
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = (
        wintypes.HMONITOR, ctypes.POINTER(_MONITORINFOEXW),
    )
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    return user32


def _windows(user32, psutil_module) -> list[tuple[str, int, tuple[int, int, int, int]]]:
    result = []
    callback_factory = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    callback_type = callback_factory(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(handle, _data):
        if not user32.IsWindowVisible(handle):
            return True
        length = user32.GetWindowTextLengthW(handle)
        if length <= 0:
            return True
        title = ctypes.create_unicode_buffer(min(length + 1, 512))
        user32.GetWindowTextW(handle, title, len(title))
        if not title.value.strip():
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        try:
            executable = psutil_module.Process(pid.value).name().lower()
        except (psutil_module.NoSuchProcess, psutil_module.AccessDenied, OSError):
            return True
        rect = _RECT()
        if not user32.GetWindowRect(handle, ctypes.byref(rect)):
            return True
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width > 0 and height > 0:
            result.append((executable, int(handle), (
                rect.left, rect.top, width, height,
            )))
        return True

    callback = callback_type(visit)
    if not user32.EnumWindows(callback, 0):
        raise OSError("Could not enumerate desktop windows")
    return result


def save_layout(path: Path) -> bool:
    user32 = _api()
    try:
        import psutil
    except ImportError as exc:
        raise RuntimeError("Window layout support requires psutil") from exc
    windows = _windows(user32, psutil)
    counts: dict[str, int] = {}
    entries = []
    for executable, _handle, rect in windows:
        index = counts.get(executable, 0)
        counts[executable] = index + 1
        entries.append({
            "exe": executable,
            "index": index,
            "rect": list(rect),
        })
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(entries, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)
    return bool(entries)


def restore_layout(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(entries, list) or len(entries) > 256:
        return False
    user32 = _api()
    try:
        import psutil
    except ImportError as exc:
        raise RuntimeError("Window layout support requires psutil") from exc
    current = _windows(user32, psutil)
    by_executable: dict[str, list[tuple[int, tuple[int, int, int, int]]]] = {}
    for executable, handle, rect in current:
        by_executable.setdefault(executable, []).append((handle, rect))
    restored = False
    used: set[int] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        executable = entry.get("exe")
        index = entry.get("index")
        rect = entry.get("rect")
        if (
            not isinstance(executable, str)
            or not isinstance(index, int)
            or isinstance(index, bool)
            or not isinstance(rect, list)
            or len(rect) != 4
            or any(not isinstance(value, int) or isinstance(value, bool) for value in rect)
        ):
            continue
        candidates = by_executable.get(executable, [])
        if index < 0 or index >= len(candidates):
            continue
        handle, _ = candidates[index]
        if handle in used:
            continue
        x, y, width, height = rect
        if width <= 0 or height <= 0 or width > 32768 or height > 32768:
            continue
        restored = bool(user32.SetWindowPos(
            handle, None, x, y, width, height,
            SWP_NOZORDER | SWP_NOACTIVATE,
        )) or restored
        used.add(handle)
    return restored


def tile_foreground(layout: str) -> bool:
    if layout not in _LAYOUTS:
        return False
    user32 = _api()
    handle = user32.GetForegroundWindow()
    if not handle:
        return False
    monitor = user32.MonitorFromWindow(handle, MONITOR_DEFAULTTONEAREST)
    info = _MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(info)
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    work = info.rcWork
    rect = tile_rect((work.left, work.top, work.right, work.bottom), layout)
    if rect is None:
        return False
    x1, y1, width, height = rect
    return bool(user32.SetWindowPos(
        handle, None, x1, y1, width, height,
        SWP_NOZORDER | SWP_NOACTIVATE,
    ))
