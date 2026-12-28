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


def running_executable_names(
    executable_names, psutil_module=None,
) -> set[str]:
    """Return the subset of candidate executable names currently running.

    Reads one process snapshot so callers checking many tools stay cheap.
    """
    wanted = {
        str(name).lower() for name in executable_names
        if isinstance(name, str) and name and "\\" not in name and "/" not in name
    }
    if not wanted:
        return set()
    try:
        if psutil_module is None:
            import psutil as psutil_module
    except ImportError:
        return set()
    found: set[str] = set()
    try:
        for process in psutil_module.process_iter(["name"]):
            try:
                name = process.info.get("name")
            except (AttributeError, Exception):
                continue
            if isinstance(name, str) and name.lower() in wanted:
                found.add(name.lower())
    except Exception:
        return found
    return found
