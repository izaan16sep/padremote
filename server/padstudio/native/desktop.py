from __future__ import annotations

from ..winapi import native_settings


def set_desktop_icons_visible(visible: bool) -> bool:
    try:
        return native_settings.set_desktop_icons_visible(visible)
    except OSError:
        return False


def set_taskbar_visible(visible: bool) -> bool:
    try:
        return native_settings.set_taskbar_visible(visible)
    except OSError:
        return False


def get_desktop_icons_visible() -> bool:
    return native_settings.read_desktop_icons_visible()


def get_taskbar_visible() -> bool:
    return native_settings.read_taskbar_visible()
