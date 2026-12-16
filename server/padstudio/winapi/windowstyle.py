from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import Qt

from .osinfo import windows_build_number

log = logging.getLogger(__name__)

_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000
_WS_EX_NOACTIVATE = 0x08000000


def dark_title_bar_attributes(build: int | None) -> tuple[int, int]:
    if build is not None and build >= 22000:
        return 20, 19
    return 19, 20


def apply_dark_title_bar(
    window, build: int | None = None, dwm_api=None,
) -> bool:
    if sys.platform != "win32":
        return False
    build = windows_build_number() if build is None else build
    hwnd = int(window.winId())
    api = dwm_api or ctypes.windll.dwmapi.DwmSetWindowAttribute
    value = ctypes.c_int(1)
    for attribute in dark_title_bar_attributes(build):
        result = api(
            hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value),
        )
        if result == 0:
            return True
    log.warning("Windows did not accept a dark title-bar attribute.")
    return False


def raise_existing_studio(user32=None) -> bool:
    if sys.platform != "win32":
        return False
    api = user32 or ctypes.windll.user32
    hwnd = api.FindWindowW(None, "PadRemote Studio")
    if not hwnd:
        return False
    api.ShowWindow(hwnd, 9)
    return bool(api.SetForegroundWindow(hwnd))


def apply_island_window_style(window, user32=None) -> bool:
    window.setWindowFlags(
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint
        | Qt.WindowType.Tool
        | Qt.WindowType.WindowDoesNotAcceptFocus
    )
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    window.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
    if sys.platform != "win32":
        return False

    api = user32 or ctypes.windll.user32
    get_style = getattr(api, "GetWindowLongPtrW", None)
    set_style = getattr(api, "SetWindowLongPtrW", None)
    if get_style is None or set_style is None:
        get_style = getattr(api, "GetWindowLongW", None)
        set_style = getattr(api, "SetWindowLongW", None)
    if get_style is None or set_style is None:
        log.warning("Windows Island window styles are unavailable.")
        return False

    if user32 is None:
        result_type = (
            ctypes.c_ssize_t
            if getattr(get_style, "__name__", "") == "GetWindowLongPtrW"
            else ctypes.c_long
        )
        get_style.argtypes = (ctypes.c_void_p, ctypes.c_int)
        get_style.restype = result_type
        set_style.argtypes = (
            ctypes.c_void_p,
            ctypes.c_int,
            result_type,
        )
        set_style.restype = result_type
    hwnd = int(window.winId())
    style = int(get_style(hwnd, _GWL_EXSTYLE))
    desired = (style | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE) & ~_WS_EX_APPWINDOW
    if desired != style:
        set_style(hwnd, _GWL_EXSTYLE, desired)
    applied = int(get_style(hwnd, _GWL_EXSTYLE))
    required = _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE
    return (
        applied & required == required
        and applied & _WS_EX_APPWINDOW == 0
    )
