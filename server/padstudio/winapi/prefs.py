from __future__ import annotations

import sys


_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def transparency_effects_enabled(
    winreg_module=None, *, platform: str | None = None,
) -> bool:
    if (platform or sys.platform) != "win32":
        return True
    try:
        if winreg_module is None:
            import winreg as winreg_module
        with winreg_module.OpenKey(
            winreg_module.HKEY_CURRENT_USER, _PERSONALIZE,
        ) as key:
            value, _kind = winreg_module.QueryValueEx(
                key, "EnableTransparency",
            )
    except (ImportError, OSError, AttributeError, TypeError):
        return True
    return value != 0 if isinstance(value, int) and not isinstance(value, bool) else True
