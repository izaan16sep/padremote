from __future__ import annotations

import ctypes
import subprocess
import sys
from ctypes import wintypes

from ..core.runner import Runner


QDC_ONLY_ACTIVE_PATHS = 0x00000002
ERROR_INSUFFICIENT_BUFFER = 122
DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL = 0x80000000
_DISPLAY_SWITCH_ARGS = {
    "internal": "/internal",
    "clone": "/clone",
    "extend": "/extend",
    "external": "/external",
}


class _Luid(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.LONG)]


class _SourceInfo(ctypes.Structure):
    _fields_ = [
        ("adapter", _Luid), ("id", wintypes.UINT),
        ("mode_index", wintypes.UINT), ("status", wintypes.UINT),
    ]


class _Rational(ctypes.Structure):
    _fields_ = [("numerator", wintypes.UINT), ("denominator", wintypes.UINT)]


class _TargetInfo(ctypes.Structure):
    _fields_ = [
        ("adapter", _Luid), ("id", wintypes.UINT),
        ("mode_index", wintypes.UINT), ("technology", ctypes.c_int32),
        ("rotation", wintypes.UINT), ("scaling", wintypes.UINT),
        ("refresh_rate", _Rational), ("scanline", wintypes.UINT),
        ("available", wintypes.BOOL), ("status", wintypes.UINT),
    ]


class _PathInfo(ctypes.Structure):
    _fields_ = [
        ("source", _SourceInfo), ("target", _TargetInfo),
        ("flags", wintypes.UINT),
    ]


class _ModeInfo(ctypes.Structure):
    _fields_ = [
        ("info_type", wintypes.UINT), ("id", wintypes.UINT),
        ("adapter", _Luid), ("data", ctypes.c_ubyte * 48),
    ]


def classify_active_paths(paths: list[tuple[int, int]]) -> str | None:
    if not paths:
        return None
    sources = {source_id for source_id, _ in paths}
    if len(paths) > 1:
        return "clone" if len(sources) == 1 else "extend"
    return (
        "internal"
        if paths[0][1] == DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL
        else "external"
    )


def read_display_mode(user32=None) -> str | None:
    if sys.platform != "win32" and user32 is None:
        return None
    if user32 is None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_sizes = user32.GetDisplayConfigBufferSizes
    query = user32.QueryDisplayConfig
    get_sizes.argtypes = (
        wintypes.UINT, ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(wintypes.UINT),
    )
    get_sizes.restype = wintypes.LONG
    query.argtypes = (
        wintypes.UINT, ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(_PathInfo), ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(_ModeInfo), ctypes.c_void_p,
    )
    query.restype = wintypes.LONG

    for _ in range(2):
        path_count = wintypes.UINT()
        mode_count = wintypes.UINT()
        result = get_sizes(
            QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(path_count), ctypes.byref(mode_count),
        )
        if result != 0:
            return None
        paths = (_PathInfo * path_count.value)()
        modes = (_ModeInfo * mode_count.value)()
        result = query(
            QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(path_count), paths,
            ctypes.byref(mode_count), modes, None,
        )
        if result == ERROR_INSUFFICIENT_BUFFER:
            continue
        if result != 0:
            return None
        return classify_active_paths([
            (path.source.id, path.target.technology)
            for path in paths[:path_count.value]
        ])
    return None


def set_display_mode(mode: str, runner: Runner | None = None) -> bool:
    argument = _DISPLAY_SWITCH_ARGS.get(mode)
    if argument is None:
        return False
    try:
        result = (runner or Runner()).run(
            ["DisplaySwitch.exe", argument], timeout=5.0
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("DisplaySwitch.exe did not finish in time") from exc
    return result.returncode == 0


def restore_display_mode(mode: object) -> bool:
    return isinstance(mode, str) and set_display_mode(mode)
