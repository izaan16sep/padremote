from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger(__name__)

_RUNNING_D3D_FULLSCREEN = 3


def is_fullscreen(shell32=None) -> bool:
    if sys.platform != "win32":
        return False
    api = shell32 or getattr(ctypes.windll, "shell32", None)
    query = getattr(api, "SHQueryUserNotificationState", None)
    if query is None:
        log.warning("Windows fullscreen detection is unavailable.")
        return False
    state = ctypes.c_int()
    try:
        result = query(ctypes.byref(state))
    except (OSError, TypeError, ValueError) as exc:
        log.warning("Windows fullscreen detection failed: %s", exc)
        return False
    if result != 0:
        log.warning("Windows fullscreen detection returned HRESULT %s.", result)
        return False
    return state.value == _RUNNING_D3D_FULLSCREEN
