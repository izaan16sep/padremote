from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

from ..ui.island.placement import Rect
from .foreground import process_executable


GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
GW_OWNER = 4


class _RECT(ctypes.Structure):
    _fields_ = (
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    )


@dataclass(frozen=True)
class WindowInfo:
    handle: int
    process_id: int
    executable: str
    rect: Rect
    topmost: bool
    captioned: bool
    visible: bool
    owned: bool
    tool_window: bool
    app_window: bool


def _get_long(user32, hwnd: int, index: int) -> int:
    getter = getattr(user32, "GetWindowLongPtrW", None)
    if getter is None:
        getter = getattr(user32, "GetWindowLongW", None)
    return int(getter(hwnd, index)) if getter is not None else 0


def list_windows(
    *,
    user32=None,
    kernel32=None,
    executable_resolver=None,
) -> list[WindowInfo]:
    if sys.platform != "win32" and user32 is None:
        return []
    api = user32 or ctypes.windll.user32
    resolver = executable_resolver or (
        lambda pid: process_executable(pid, kernel32)
    )
    enum_windows = getattr(api, "EnumWindows", None)
    get_rect = getattr(api, "GetWindowRect", None)
    is_visible = getattr(api, "IsWindowVisible", None)
    get_owner = getattr(api, "GetWindow", None)
    get_pid = getattr(api, "GetWindowThreadProcessId", None)
    if not all((enum_windows, get_rect, is_visible, get_pid)):
        return []

    windows = []

    def visit(hwnd, _parameter=0):
        if not is_visible(hwnd):
            return True
        bounds = _RECT()
        if not get_rect(hwnd, ctypes.byref(bounds)):
            return True
        pid = wintypes.DWORD()
        get_pid(hwnd, ctypes.byref(pid))
        executable = resolver(pid.value)
        if not executable:
            return True
        ex_style = _get_long(api, hwnd, GWL_EXSTYLE)
        style = _get_long(api, hwnd, GWL_STYLE)
        windows.append(WindowInfo(
            handle=int(hwnd),
            process_id=pid.value,
            executable=executable,
            rect=Rect(
                bounds.left, bounds.top,
                max(0, bounds.right - bounds.left),
                max(0, bounds.bottom - bounds.top),
            ),
            topmost=bool(ex_style & WS_EX_TOPMOST),
            captioned=bool(style & WS_CAPTION),
            visible=True,
            owned=bool(get_owner(hwnd, GW_OWNER)) if get_owner else False,
            tool_window=bool(ex_style & WS_EX_TOOLWINDOW),
            app_window=bool(ex_style & WS_EX_APPWINDOW),
        ))
        return True

    if sys.platform == "win32" and user32 is None:
        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM,
        )
        enum_windows(callback_type(visit), 0)
    else:
        enum_windows(visit, 0)
    return windows


def visible_executables(
    *, user32=None, kernel32=None, current_pid: int | None = None,
    executable_resolver=None,
) -> list[str]:
    if current_pid is None:
        current_pid = __import__("os").getpid()
    names = []
    seen = set()
    for window in list_windows(
        user32=user32,
        kernel32=kernel32,
        executable_resolver=executable_resolver,
    ):
        key = window.executable.casefold()
        if window.process_id == current_pid or key in seen:
            continue
        seen.add(key)
        names.append(window.executable)
    return names


def overlapping_islands(
    compact_rect: Rect,
    ignored=(),
    *,
    user32=None,
    kernel32=None,
    current_pid: int | None = None,
    scale: float = 1.0,
    executable_resolver=None,
) -> list[str]:
    if current_pid is None:
        current_pid = __import__("os").getpid()
    grow = round(16 * max(scale, 0.0))
    target = Rect(
        compact_rect.x - grow,
        compact_rect.y - grow,
        compact_rect.width + 2 * grow,
        compact_rect.height + 2 * grow,
    )
    ignored_names = {
        name.casefold() for name in ignored if isinstance(name, str)
    }
    matches = []
    for window in list_windows(
        user32=user32,
        kernel32=kernel32,
        executable_resolver=executable_resolver,
    ):
        if (
            window.process_id == current_pid
            or not window.topmost
            or window.captioned
            or window.owned
            or (window.tool_window and not window.app_window)
            or window.rect.height > round(160 * max(scale, 0.0))
            or window.rect.intersection_area(target) <= 0
            or window.executable.casefold() in ignored_names
        ):
            continue
        if window.executable not in matches:
            matches.append(window.executable)
    return matches
