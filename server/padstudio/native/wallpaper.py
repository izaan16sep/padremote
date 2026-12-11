from __future__ import annotations

from ..winapi import native_settings


def set_wallpaper(path: str) -> bool:
    try:
        return native_settings.set_wallpaper(path)
    except OSError:
        return False


def get_wallpaper() -> str:
    return native_settings.read_wallpaper()
