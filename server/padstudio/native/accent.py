from __future__ import annotations

from ..winapi import native_settings


def set_accent_color_rgb(red: int, green: int, blue: int) -> bool:
    try:
        return native_settings.set_accent_color_rgb(red, green, blue)
    except OSError:
        return False
