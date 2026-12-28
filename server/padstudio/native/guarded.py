from __future__ import annotations

from pathlib import Path

from ..core.guard import SettingsJournal
from ..core.guarded_settings import GuardedSettings, SettingHandler
from ..winapi import display as display_api, native_settings
from . import accent, desktop, theme, wallpaper


def _apply_accent(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    red, green, blue = (value.get(name) for name in ("red", "green", "blue"))
    if not isinstance(red, int) or isinstance(red, bool):
        return False
    if not isinstance(green, int) or isinstance(green, bool):
        return False
    if not isinstance(blue, int) or isinstance(blue, bool):
        return False
    return accent.set_accent_color_rgb(red, green, blue)


def create_native_settings(journal_path: Path) -> GuardedSettings:
    def read_display_mode() -> str:
        mode = display_api.read_display_mode()
        if mode is None:
            raise RuntimeError("The current Windows display mode could not be determined")
        return mode

    return GuardedSettings(
        SettingsJournal(journal_path),
        {
            "theme": SettingHandler(
                theme.read_theme,
                lambda value: isinstance(value, bool) and theme.set_theme(value),
                theme.restore_theme,
            ),
            "accent": SettingHandler(
                native_settings.read_accent_color,
                _apply_accent,
                native_settings.restore_accent_color,
            ),
            "desktop_icons": SettingHandler(
                desktop.get_desktop_icons_visible,
                lambda value: isinstance(value, bool)
                and desktop.set_desktop_icons_visible(value),
                lambda value: isinstance(value, bool)
                and desktop.set_desktop_icons_visible(value),
            ),
            "taskbar": SettingHandler(
                desktop.get_taskbar_visible,
                lambda value: isinstance(value, bool)
                and desktop.set_taskbar_visible(value),
                lambda value: isinstance(value, bool)
                and desktop.set_taskbar_visible(value),
            ),
            "wallpaper": SettingHandler(
                wallpaper.get_wallpaper,
                lambda value: isinstance(value, str)
                and wallpaper.set_wallpaper(value),
                lambda value: isinstance(value, str)
                and wallpaper.set_wallpaper(value),
            ),
            "display_mode": SettingHandler(
                read_display_mode,
                lambda value: isinstance(value, str)
                and display_api.set_display_mode(value),
                display_api.restore_display_mode,
            ),
            "wallpaper_fit": SettingHandler(
                native_settings.read_fit_mode,
                lambda value: isinstance(value, str)
                and native_settings.set_fit_mode(value),
                lambda value: isinstance(value, str)
                and native_settings.set_fit_mode(value),
            ),
        },
    )
