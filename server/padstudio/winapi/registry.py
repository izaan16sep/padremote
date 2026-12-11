from __future__ import annotations

import sys
from pathlib import Path


def find_app_executable(executable: str) -> str | None:
    if sys.platform != "win32" or not executable or Path(executable).name != executable:
        return None
    import winreg

    subkey = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{executable}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_QUERY_VALUE) as key:
                path = winreg.QueryValueEx(key, None)[0]
            if isinstance(path, str) and Path(path).is_file():
                return path
        except FileNotFoundError:
            continue
        except OSError:
            continue
    return None
