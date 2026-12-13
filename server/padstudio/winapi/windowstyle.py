from __future__ import annotations

import ctypes
import logging
import sys

from .osinfo import windows_build_number

log = logging.getLogger(__name__)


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
