from __future__ import annotations

from ..winapi import native_settings

def set_theme(dark: bool) -> bool:
    try:
        return native_settings.set_theme(dark)
    except OSError:
        return False


def read_theme() -> dict[str, int | None]:
    return native_settings.read_theme()


def restore_theme(values: object) -> bool:
    try:
        return native_settings.restore_theme(values)
    except OSError:
        return False
