from __future__ import annotations

import sys


def process_running(executable_name: str) -> bool:
    if sys.platform != "win32":
        return False
    if not executable_name or "\\" in executable_name or "/" in executable_name:
        return False
    try:
        import psutil
    except ImportError:
        return False
    target = executable_name.lower()
    for process in psutil.process_iter(["name"]):
        try:
            name = process.info.get("name")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if isinstance(name, str) and name.lower() == target:
            return True
    return False
