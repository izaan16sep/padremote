from __future__ import annotations

import ctypes
import sys

from .osinfo import windows_build_number


WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
CAPTURE_EXCLUSION_MIN_BUILD = 19041


def capture_exclusion_supported(build: int | None = None) -> bool:
    if build is None:
        build = windows_build_number()
    return (
        isinstance(build, int)
        and not isinstance(build, bool)
        and build >= CAPTURE_EXCLUSION_MIN_BUILD
    )


def set_capture_exclusion(
    hwnd: int,
    enabled: bool,
    *,
    build: int | None = None,
    user32=None,
) -> bool:
    if not hwnd or not capture_exclusion_supported(build):
        return False
    if sys.platform != "win32" and user32 is None:
        return False
    api = user32 or ctypes.windll.user32
    setter = getattr(api, "SetWindowDisplayAffinity", None)
    if setter is None:
        return False
    affinity = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
    try:
        return bool(setter(hwnd, affinity))
    except (OSError, TypeError, ValueError):
        return False
