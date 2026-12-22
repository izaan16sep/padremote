from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def process_executable(pid: int, kernel32=None) -> str | None:
    if pid <= 0 or (sys.platform != "win32" and kernel32 is None):
        return None
    api = kernel32 or ctypes.windll.kernel32
    process = api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not process:
        return None
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(path))
        if not api.QueryFullProcessImageNameW(
            process, 0, path, ctypes.byref(size),
        ):
            return None
        name = Path(path.value).name
        return name if name and name not in {".", ".."} else None
    finally:
        api.CloseHandle(process)


def foreground_executable(user32=None, kernel32=None) -> str | None:
    if sys.platform != "win32" and (user32 is None or kernel32 is None):
        return None
    user = user32 or ctypes.windll.user32
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return process_executable(pid.value, kernel32)


def executable_matches(executable: str | None, names) -> bool:
    if not isinstance(executable, str) or not executable:
        return False
    target = executable.casefold()
    return any(
        isinstance(name, str) and name.casefold() == target
        for name in names
    )
