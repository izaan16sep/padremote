from __future__ import annotations

import sys
from pathlib import Path


def set_island_autostart(enabled: bool, executable: Path) -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    if not executable.is_file():
        return False
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        name = "PadRemoteIsland"
        if enabled:
            winreg.SetValueEx(
                key, name, 0, winreg.REG_SZ,
                f'"{executable}" --island',
            )
        else:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
    return True
