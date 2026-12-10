"""Lock, sleep, restart, shutdown and cancel (Section 4.2 `power`, 8, M6).

The phone sends only an intent name (rule 8). This table is the only thing that can run;
there is no path or command text from the network. Restart and shutdown use a fixed delay
(config.POWER_DELAY_S) so the user can cancel. `dry_run` runs nothing at all.
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
from dataclasses import dataclass

from . import config

log = logging.getLogger(__name__)

ACTIONS = ("lock", "sleep", "restart", "shutdown", "cancel")
_CREATE_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class PowerResult:
    action: str
    ok: bool
    detail: str


def command_for(action: str) -> list[str] | None:
    """The argv for an action, or None for lock (a Win32 call) and unknown names."""
    delay = str(config.POWER_DELAY_S)
    return {
        "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
        "restart": ["shutdown", "/r", "/t", delay],
        "shutdown": ["shutdown", "/s", "/t", delay],
        "cancel": ["shutdown", "/a"],
    }.get(action)


def _lock_workstation() -> bool:
    return bool(ctypes.WinDLL("user32").LockWorkStation())  # type: ignore[attr-defined]


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    flags = _CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(
        argv,
        capture_output=True,
        timeout=config.POWER_CMD_TIMEOUT_S,
        creationflags=flags,
        check=False,
    )


def perform(action: object, dry_run: bool = False) -> PowerResult:
    """Run one power intent. Never raises: a refused command is a normal result."""
    if not isinstance(action, str) or action not in ACTIONS:
        return PowerResult(str(action), False, "unknown action")
    if dry_run:
        log.info("dry-run: power %s not performed", action)
        return PowerResult(action, False, "dry-run")

    try:
        if action == "lock":
            ok = _lock_workstation()
            return PowerResult(action, ok, "locked" if ok else "Windows refused to lock")
        argv = command_for(action)
        assert argv is not None
        done = _run(argv)
        ok = done.returncode == 0
        log.info("power %s -> exit code %s", action, done.returncode)
        return PowerResult(action, ok, f"exit code {done.returncode}")
    except subprocess.TimeoutExpired:
        log.warning("power %s timed out", action)
        return PowerResult(action, False, "timed out")
    except Exception as exc:  # OSError, missing user32 on a test machine, ...
        log.warning("power %s failed: %s", action, exc)
        return PowerResult(action, False, str(exc))
