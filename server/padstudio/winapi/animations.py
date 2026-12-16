from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger(__name__)

_SPI_GETCLIENTAREAANIMATION = 0x1042


def show_animations_enabled(user32=None) -> bool:
    if sys.platform != "win32":
        return True
    api = user32 or ctypes.windll.user32
    query = getattr(api, "SystemParametersInfoW", None)
    if query is None:
        log.warning("Windows animation preference is unavailable.")
        return True
    enabled = ctypes.c_int()
    try:
        succeeded = query(
            _SPI_GETCLIENTAREAANIMATION,
            0,
            ctypes.byref(enabled),
            0,
        )
    except (OSError, TypeError, ValueError) as exc:
        log.warning("Windows animation preference query failed: %s", exc)
        return True
    if not succeeded:
        log.warning("Windows animation preference query was refused.")
        return True
    return bool(enabled.value)
