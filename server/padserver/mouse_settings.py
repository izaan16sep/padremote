"""Automatic pointer settings (Section 5.6.1, change C-02).

While the server runs, Windows must not apply its own pointer acceleration: *Enhance
pointer precision* is off and the pointer speed sits at the 1:1 position, so the phone's
speed curve is the only acceleration in the chain.

Changes are session-only. Every write uses SPIF_SENDCHANGE and never SPIF_UPDATEINIFILE,
so nothing is stored in the registry and a reboot always brings the user's settings back.
A backup file makes that true even if this process is killed without running restore().
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone

from . import config

log = logging.getLogger(__name__)

# --- SystemParametersInfoW constants (winuser.h) ---
SPI_GETMOUSE = 0x0003
SPI_SETMOUSE = 0x0004
SPI_GETMOUSESPEED = 0x0070
SPI_SETMOUSESPEED = 0x0071
SPIF_SENDCHANGE = 0x02

MOUSE_PARAM_COUNT = 3
ACCEL_INDEX = 2
BACKUP_VERSION = 1


class _SystemCalls:
    """Wraps the two SystemParametersInfoW reads/writes we need.

    Kept in one object so tests can swap the whole thing for a fake.
    """

    def __init__(self) -> None:
        self._api = None

    def available(self) -> bool:
        return sys.platform == "win32"

    def _user32(self):
        if self._api is None:
            import ctypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.SystemParametersInfoW.argtypes = (
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            )
            user32.SystemParametersInfoW.restype = ctypes.c_int
            self._api = (ctypes, user32)
        return self._api

    def get_mouse(self) -> list[int] | None:
        """SPI_GETMOUSE: three ints, [threshold1, threshold2, acceleration]."""
        ctypes, user32 = self._user32()
        values = (ctypes.c_int * MOUSE_PARAM_COUNT)()
        if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, ctypes.byref(values), 0):
            return None
        return [int(value) for value in values]

    def set_mouse(self, values: list[int]) -> bool:
        ctypes, user32 = self._user32()
        buffer = (ctypes.c_int * MOUSE_PARAM_COUNT)(*values)
        ok = user32.SystemParametersInfoW(
            SPI_SETMOUSE, 0, ctypes.byref(buffer), SPIF_SENDCHANGE
        )
        return bool(ok)

    def get_speed(self) -> int | None:
        ctypes, user32 = self._user32()
        value = ctypes.c_int()
        if not user32.SystemParametersInfoW(SPI_GETMOUSESPEED, 0, ctypes.byref(value), 0):
            return None
        return int(value.value)

    def set_speed(self, speed: int) -> bool:
        ctypes, user32 = self._user32()
        ok = user32.SystemParametersInfoW(
            SPI_SETMOUSESPEED, 0, ctypes.c_void_p(speed), SPIF_SENDCHANGE
        )
        return bool(ok)


_syscalls = _SystemCalls()


def apply() -> bool:
    """Turn off Enhance pointer precision and set the 1:1 pointer speed.

    Returns True when the settings are in place (or were already correct).
    """
    if not config.MOUSE_AUTOFIX:
        log.info("MOUSE_AUTOFIX is off; Windows pointer settings left alone")
        return False
    if not _syscalls.available():
        log.info("not running on Windows; pointer settings left alone")
        return False

    if not _clear_previous_backup():
        return False

    mouse = _syscalls.get_mouse()
    speed = _syscalls.get_speed()
    if mouse is None or speed is None:
        log.warning("could not read the current pointer settings; leaving them alone")
        return False

    state = {
        "version": BACKUP_VERSION,
        "mouse": [int(value) for value in mouse],
        "speed": int(speed),
        "enhance_changed": int(mouse[ACCEL_INDEX]) != 0,
        "speed_changed": int(speed) != config.MOUSE_SPEED_TARGET,
        "saved_at": _timestamp(),
    }
    if not _write_backup(state):
        # Without a backup we could not undo the change, so we make none.
        return False

    ok = True
    if state["enhance_changed"]:
        target = list(state["mouse"])
        target[ACCEL_INDEX] = 0
        ok = _syscalls.set_mouse(target) and ok
    if state["speed_changed"]:
        ok = _syscalls.set_speed(config.MOUSE_SPEED_TARGET) and ok

    if ok:
        log.info(
            "pointer settings applied (Enhance pointer precision off, speed %d); "
            "originals saved for restore",
            config.MOUSE_SPEED_TARGET,
        )
    else:
        log.error("could not apply the pointer settings; will still try to restore on exit")
    return ok


def restore() -> bool:
    """Put the user's original pointer settings back. No-op without a backup file."""
    state = _read_backup()
    if state is None:
        return False

    mouse = state.get("mouse") or []
    ok = True

    if state.get("enhance_changed") and len(mouse) == MOUSE_PARAM_COUNT:
        current = _syscalls.get_mouse()
        # Never write a value that is already there: an untouched setting stays untouched.
        if current is None or int(current[ACCEL_INDEX]) != int(mouse[ACCEL_INDEX]):
            ok = _syscalls.set_mouse([int(value) for value in mouse]) and ok

    if state.get("speed_changed"):
        current = _syscalls.get_speed()
        if current is None or int(current) != int(state["speed"]):
            ok = _syscalls.set_speed(int(state["speed"])) and ok

    if ok:
        _delete_backup()
        log.info("pointer settings restored")
    else:
        log.error(
            "could not restore the pointer settings; %s kept for the next start",
            config.MOUSE_BACKUP_PATH.name,
        )
    return ok


def recover() -> bool:
    """Repair the pointer settings after a crashed run, if a backup was left behind."""
    if _read_backup() is None:
        return False
    log.warning("found %s from a previous run; restoring first", config.MOUSE_BACKUP_PATH.name)
    return restore()


def _clear_previous_backup() -> bool:
    if _read_backup() is None:
        return True
    if recover():
        return True
    log.error("could not undo the previous run's pointer settings; not changing them again")
    return False


# --- backup file ---
def _read_backup() -> dict | None:
    try:
        with open(config.MOUSE_BACKUP_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != BACKUP_VERSION:
        return None
    if not isinstance(data.get("mouse"), list):
        return None
    return data


def _write_backup(state: dict) -> bool:
    path = config.MOUSE_BACKUP_PATH
    temp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        return True
    except OSError as exc:
        log.error("could not write %s: %s", path, exc)
        try:
            temp.unlink()
        except OSError:
            pass
        return False


def _delete_backup() -> None:
    try:
        config.MOUSE_BACKUP_PATH.unlink()
    except OSError:
        pass


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
