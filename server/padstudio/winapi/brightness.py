from __future__ import annotations

import sys
import threading
from typing import Callable

from ..core.runner import Runner

_BRIGHTNESS_QUERY = (
    "$ErrorActionPreference='Stop';"
    "$v=Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness "
    "-ErrorAction Stop | Select-Object -First 1 -ExpandProperty CurrentBrightness;"
    "if ($null -ne $v) { [int]$v }"
)
_WMI_QUERY = "SELECT CurrentBrightness FROM WmiMonitorBrightness"
_COM_STATE = threading.local()


def _com_service():
    """Return a thread-local WMI scripting service (one COM setup per thread)."""
    service = getattr(_COM_STATE, "service", None)
    if service is not None:
        return service
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()
    locator = comtypes.client.CreateObject("WbemScripting.SWbemLocator")
    service = locator.ConnectServer(".", "root\\WMI")
    _COM_STATE.service = service
    return service


def _invalidate_com_service() -> None:
    _COM_STATE.service = None


def _read_from_service(service) -> int | None:
    for item in service.ExecQuery(_WMI_QUERY):
        value = item.Properties_.Item("CurrentBrightness").Value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        return max(0, min(100, int(round(value))))
    return None


def _read_com_brightness() -> tuple[bool, int | None]:
    """Query WmiMonitorBrightness through COM. The bool says WMI was reachable."""
    try:
        service = _com_service()
    except Exception:
        return False, None
    try:
        return True, _read_from_service(service)
    except Exception:
        _invalidate_com_service()
        return False, None


def read_brightness(
    runner: Runner | None = None,
    *,
    platform: str | None = None,
    wmi_service=None,
) -> int | None:
    """Read WmiMonitorBrightness. Returns None on desktops or any failure.

    The default path uses the WMI scripting COM interface (fast enough for
    the hub's periodically throttled worker poll). Passing a fake ``runner``
    or ``wmi_service`` exercises the PowerShell fallback or the pure property
    reader.
    """
    platform = sys.platform if platform is None else platform
    if platform != "win32":
        return None
    if wmi_service is not None:
        try:
            return _read_from_service(wmi_service)
        except Exception:
            return None
    if runner is not None:
        return _read_powershell(runner)
    ok, value = _read_com_brightness()
    if ok:
        return value
    return _read_powershell(Runner())


def _read_powershell(runner: Runner) -> int | None:
    try:
        result = runner.run(
            [
                "powershell", "-NoProfile", "-NonInteractive",
                "-Command", _BRIGHTNESS_QUERY,
            ],
            timeout=5.0,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None
    for line in str(result.stdout or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            value = int(round(float(stripped)))
        except ValueError:
            continue
        return max(0, min(100, value))
    return None


def brightness_available(
    reader: Callable[[], int | None] = read_brightness,
) -> bool:
    try:
        return reader() is not None
    except Exception:
        return False
