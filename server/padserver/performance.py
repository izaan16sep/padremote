"""PC performance mode (Section 5.6.2, change C-14).

While the server runs, do silently what a user would otherwise do by hand, and put
everything back when it stops: keep the PC awake, stop Windows throttling this process,
switch to a High performance plan if one exists, and turn Wi-Fi adapter power saving off.

Every step is best-effort. A failed step is logged and skipped; it is never fatal and
never needs administrator rights. Session-only where Windows allows it, with a backup
file written before the first change so a crash is repaired on the next start.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config

log = logging.getLogger(__name__)

# --- SetThreadExecutionState (winbase.h) ---
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

# --- SetProcessInformation (processthreadsapi.h) ---
PROCESS_POWER_THROTTLING = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

# --- powercfg ids (Section 5.6.2) ---
WIFI_SUBGROUP = "19cbb8fa-5279-450e-9fac-8a3d5fedd0c1"
WIFI_POWER_SETTING = "12bbebe6-58d6-4636-95bb-3217ef867c1a"
ULTIMATE_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH_PERFORMANCE_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
MAXIMUM_PERFORMANCE = 0          # Wi-Fi "Power Saving Mode" value 0 = maximum performance

APPLIED = "applied"
ALREADY = "already set"
SKIPPED = "skipped"

BACKUP_VERSION = 1
GUID_RE = re.compile(r"GUID:\s*([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})")
AC_RE = re.compile(r"Current AC Power Setting Index:\s*(0x[0-9a-fA-F]+)")
DC_RE = re.compile(r"Current DC Power Setting Index:\s*(0x[0-9a-fA-F]+)")


@dataclass(frozen=True)
class Step:
    """One banner line: what was done, or why it was skipped."""

    name: str
    status: str
    detail: str = ""

    def line(self) -> str:
        return f"{self.name}: {self.status}" + (f" ({self.detail})" if self.detail else "")


class _SystemCalls:
    """Every Windows/powercfg call in one object, so tests can swap the whole thing."""

    def __init__(self) -> None:
        self._api = None
        self._throttling = None

    def available(self) -> bool:
        return sys.platform == "win32"

    def _win(self):
        if self._api is None:
            import ctypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.SetThreadExecutionState.argtypes = (ctypes.c_uint,)
            kernel32.SetThreadExecutionState.restype = ctypes.c_uint
            for name in ("GetProcessInformation", "SetProcessInformation"):
                function = getattr(kernel32, name)
                function.argtypes = (
                    wintypes.HANDLE,
                    ctypes.c_int,
                    ctypes.c_void_p,
                    wintypes.DWORD,
                )
                function.restype = wintypes.BOOL
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE

            self._throttling = type(
                "PROCESS_POWER_THROTTLING_STATE",
                (ctypes.Structure,),
                {
                    "_fields_": (
                        ("Version", wintypes.DWORD),
                        ("ControlMask", wintypes.DWORD),
                        ("StateMask", wintypes.DWORD),
                    )
                },
            )
            self._api = (ctypes, kernel32)
        return self._api

    def set_thread_execution_state(self, flags: int) -> bool:
        ctypes, kernel32 = self._win()
        return bool(kernel32.SetThreadExecutionState(flags))

    def get_process_throttling(self) -> int | None:
        ctypes, kernel32 = self._win()
        state = self._throttling(PROCESS_POWER_THROTTLING_CURRENT_VERSION, 0, 0)
        ok = kernel32.GetProcessInformation(
            kernel32.GetCurrentProcess(),
            PROCESS_POWER_THROTTLING,
            ctypes.byref(state),
            ctypes.sizeof(self._throttling),
        )
        return int(state.StateMask) if ok else None

    def set_process_throttling(self, state_mask: int) -> bool:
        ctypes, kernel32 = self._win()
        state = self._throttling(
            PROCESS_POWER_THROTTLING_CURRENT_VERSION,
            PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
            int(state_mask) & PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
        )
        return bool(
            kernel32.SetProcessInformation(
                kernel32.GetCurrentProcess(),
                PROCESS_POWER_THROTTLING,
                ctypes.byref(state),
                ctypes.sizeof(self._throttling),
            )
        )

    def run_powercfg(self, args: list[str]) -> tuple[int, str]:
        try:
            done = subprocess.run(
                ["powercfg", *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=config.POWERCFG_TIMEOUT_S,
                creationflags=0x08000000,   # CREATE_NO_WINDOW
            )
        except (OSError, subprocess.SubprocessError):
            return 1, ""
        return done.returncode, (done.stdout or "") + (done.stderr or "")


_syscalls = _SystemCalls()


# --- the four steps -------------------------------------------------------
def apply() -> list[Step]:
    """Make the PC fast and keep it awake. Returns one line per step for the banner."""
    try:
        return _apply()
    except Exception:  # best-effort: an odd ctypes/driver failure must never stop the server
        log.exception("PC performance mode failed unexpectedly; carrying on without it")
        return [Step("PC performance", SKIPPED, "unexpected error, see the log")]


def _apply() -> list[Step]:
    if not config.PERFORMANCE_AUTOFIX:
        return [Step("PC performance", SKIPPED, "PERFORMANCE_AUTOFIX is off")]
    if not _syscalls.available():
        return [Step("PC performance", SKIPPED, "not running on Windows")]
    if not _clear_previous_backup():
        return [Step("PC performance", SKIPPED, "could not undo the previous run's changes")]

    current = _active_plan()
    target = choose_plan(_list_plans(), current)
    plan_changed = bool(current and target and target[0] != current)
    scheme = target[0] if plan_changed else current
    wifi = _wifi_values(scheme) if scheme else None
    throttling_before = _syscalls.get_process_throttling()

    state = {
        "version": BACKUP_VERSION,
        "keep_awake": True,
        "throttling_changed": throttling_before is not None
        and bool(throttling_before & PROCESS_POWER_THROTTLING_EXECUTION_SPEED),
        "throttling_before": throttling_before,
        "plan_changed": plan_changed,
        "plan_before": current,
        "plan_target": target[0] if target else None,
        "wifi_scheme": scheme,
        "wifi_ac_before": wifi[0] if wifi else None,
        "wifi_dc_before": wifi[1] if wifi else None,
        "wifi_ac_changed": wifi is not None and wifi[0] != MAXIMUM_PERFORMANCE,
        "wifi_dc_changed": wifi is not None and wifi[1] != MAXIMUM_PERFORMANCE,
        "saved_at": _timestamp(),
    }
    if not _write_backup(state):
        # Without a backup we could not undo the change, so we make none.
        return [Step("PC performance", SKIPPED, "could not write the backup file")]

    steps = [
        _keep_awake_step(),
        _throttling_step(throttling_before),
        _plan_step(current, target, plan_changed),
        _wifi_step(state),
    ]
    _log_steps(steps)
    return steps


def restore() -> bool:
    """Put back only the values this run changed. No-op without a backup file."""
    try:
        return _restore()
    except Exception:  # atexit/signal handlers must never raise
        log.exception(
            "could not restore the PC performance settings; %s kept for the next start",
            config.PERFORMANCE_BACKUP_PATH.name,
        )
        return False


def _restore() -> bool:
    state = _read_backup()
    if state is None:
        return False

    if state.get("keep_awake"):
        _syscalls.set_thread_execution_state(ES_CONTINUOUS)

    ok = True
    if state.get("throttling_changed") and state.get("throttling_before") is not None:
        ok = _syscalls.set_process_throttling(int(state["throttling_before"])) and ok

    scheme = state.get("wifi_scheme")
    touch_plan = False
    if scheme:
        current = _wifi_values(scheme)
        for index, changed, before in (
            ("ac", state.get("wifi_ac_changed"), state.get("wifi_ac_before")),
            ("dc", state.get("wifi_dc_changed"), state.get("wifi_dc_before")),
        ):
            if not changed or before is None:
                continue
            position = 0 if index == "ac" else 1
            if current is None or current[position] != int(before):
                ok = _set_wifi(scheme, index, int(before)) and ok
                touch_plan = True
        if touch_plan:
            _activate(scheme)   # apply the restored values on the plan that still holds them

    plan_before = state.get("plan_before")
    if state.get("plan_changed") and plan_before:
        if _active_plan() != plan_before:
            ok = _activate(plan_before) and ok

    if ok:
        _delete_backup()
        log.info("PC performance settings restored")
    else:
        log.error(
            "could not restore every PC performance setting; %s kept for the next start",
            config.PERFORMANCE_BACKUP_PATH.name,
        )
    return ok


def recover() -> bool:
    """Repair the PC after a crashed run, if a backup was left behind."""
    if _read_backup() is None:
        return False
    log.warning(
        "found %s from a previous run; restoring first",
        config.PERFORMANCE_BACKUP_PATH.name,
    )
    return restore()


def choose_plan(
    plans: list[tuple[str, str]], current: str | None
) -> tuple[str, str] | None:
    """Pick the plan to use: keep a performance plan, else Ultimate, else High performance."""
    names = dict(plans)
    if current and _is_performance_plan(current, names.get(current, "")):
        return current, names.get(current, "performance plan")

    for guid, word in ((ULTIMATE_GUID, "ultimate"), (HIGH_PERFORMANCE_GUID, "high performance")):
        for plan_guid, name in plans:
            if plan_guid == guid:
                return plan_guid, name
        for plan_guid, name in plans:
            if word in name.lower():
                return plan_guid, name
    return None


def _is_performance_plan(guid: str, name: str) -> bool:
    if guid in (ULTIMATE_GUID, HIGH_PERFORMANCE_GUID):
        return True
    lowered = name.lower()
    return "ultimate" in lowered or "high performance" in lowered


# --- individual steps (each swallows its own failure) ---------------------
def _keep_awake_step() -> Step:
    if _syscalls.set_thread_execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED):
        return Step("Keep PC awake", APPLIED)
    return Step("Keep PC awake", SKIPPED, "SetThreadExecutionState failed")


def _throttling_step(before: int | None) -> Step:
    if before is None:
        return Step("Process throttling", SKIPPED, "could not read the current state")
    if not before & PROCESS_POWER_THROTTLING_EXECUTION_SPEED:
        return Step("Process throttling", ALREADY, "off; priority ABOVE_NORMAL")
    if _syscalls.set_process_throttling(0):
        return Step("Process throttling", APPLIED, "off; priority ABOVE_NORMAL")
    return Step("Process throttling", SKIPPED, "SetProcessInformation failed")


def _plan_step(
    current: str | None, target: tuple[str, str] | None, changed: bool
) -> Step:
    if current is None:
        return Step("Power plan", SKIPPED, "could not read the active plan")
    if target is None:
        return Step("Power plan", SKIPPED, "no High performance or Ultimate Performance plan")
    name = target[1] or "performance plan"
    if not changed:
        return Step("Power plan", ALREADY, name)
    if _activate(target[0]):
        return Step("Power plan", APPLIED, name)
    return Step("Power plan", SKIPPED, "powercfg refused (may need administrator rights)")


def _wifi_step(state: dict) -> Step:
    scheme = state.get("wifi_scheme")
    if not scheme or state.get("wifi_ac_before") is None:
        return Step("Wi-Fi power saving", SKIPPED, "could not read the current setting")
    ac_changed = bool(state.get("wifi_ac_changed"))
    dc_changed = bool(state.get("wifi_dc_changed"))
    if not ac_changed and not dc_changed:
        return Step("Wi-Fi power saving", ALREADY, "Maximum Performance")

    ok = True
    if ac_changed:
        ok = _set_wifi(scheme, "ac", MAXIMUM_PERFORMANCE) and ok
    if dc_changed:
        ok = _set_wifi(scheme, "dc", MAXIMUM_PERFORMANCE) and ok
    if not ok:
        return Step(
            "Wi-Fi power saving",
            SKIPPED,
            "powercfg refused (may need administrator rights)",
        )
    if not _activate(scheme):
        return Step("Wi-Fi power saving", APPLIED, "Maximum Performance (re-activation failed)")
    return Step("Wi-Fi power saving", APPLIED, "Maximum Performance")


def _log_steps(steps: list[Step]) -> None:
    for step in steps:
        if step.status == SKIPPED:
            log.warning("PC performance: %s", step.line())
        else:
            log.info("PC performance: %s", step.line())


# --- powercfg (read-only apart from setactive / set*valueindex) -----------
def _active_plan() -> str | None:
    code, out = _syscalls.run_powercfg(["/getactivescheme"])
    match = GUID_RE.search(out) if code == 0 else None
    return match.group(1).lower() if match else None


def _list_plans() -> list[tuple[str, str]]:
    code, out = _syscalls.run_powercfg(["/list"])
    if code != 0:
        return []
    return _parse_plans(out)


def _parse_plans(text: str) -> list[tuple[str, str]]:
    """Parse `powercfg /list`; names may contain parentheses and end with the active `*`."""
    plans: list[tuple[str, str]] = []
    for line in text.splitlines():
        match = GUID_RE.search(line)
        if not match:
            continue
        guid = match.group(1).lower()
        rest = line[match.end():].strip().rstrip("*").strip()
        name = rest[1:-1].strip() if rest.startswith("(") and rest.endswith(")") else ""
        if all(guid != existing for existing, _ in plans):
            plans.append((guid, name))
    return plans


def _wifi_values(scheme: str) -> tuple[int, int] | None:
    code, out = _syscalls.run_powercfg(
        ["/query", scheme, WIFI_SUBGROUP, WIFI_POWER_SETTING]
    )
    if code != 0:
        return None
    ac, dc = AC_RE.search(out), DC_RE.search(out)
    if not ac or not dc:
        return None
    return int(ac.group(1), 16), int(dc.group(1), 16)


def _set_wifi(scheme: str, index: str, value: int) -> bool:
    verb = "/setacvalueindex" if index == "ac" else "/setdcvalueindex"
    code, _ = _syscalls.run_powercfg(
        [verb, scheme, WIFI_SUBGROUP, WIFI_POWER_SETTING, str(value)]
    )
    return code == 0


def _activate(scheme: str) -> bool:
    code, _ = _syscalls.run_powercfg(["/setactive", scheme])
    return code == 0


# --- backup file ---
def _clear_previous_backup() -> bool:
    if _read_backup() is None:
        return True
    if recover():
        return True
    log.error("could not undo the previous run's performance settings; not changing them again")
    return False


def _read_backup() -> dict | None:
    try:
        with open(config.PERFORMANCE_BACKUP_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != BACKUP_VERSION:
        return None
    return data


def _write_backup(state: dict) -> bool:
    path = config.PERFORMANCE_BACKUP_PATH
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
        config.PERFORMANCE_BACKUP_PATH.unlink()
    except OSError:
        pass


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
