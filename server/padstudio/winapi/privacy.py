from __future__ import annotations

import sys
from dataclasses import dataclass

from .osinfo import windows_build_number


CONSENT_STORE_MIN_BUILD = 18362
CONSENT_STORE_PATH = (
    r"Software\Microsoft\Windows\CurrentVersion"
    r"\CapabilityAccessManager\ConsentStore"
)
DEVICE_CLASSES = ("webcam", "microphone")


@dataclass(frozen=True)
class PrivacyStatus:
    available: bool
    camera: bool = False
    microphone: bool = False


def _values_in_use(start, stop) -> bool:
    if isinstance(start, bool) or isinstance(stop, bool):
        return False
    if not isinstance(start, (int, float)) or not isinstance(stop, (int, float)):
        return False
    return stop == 0 or start > stop


def _class_in_use(winreg, root, device_class: str) -> bool | None:
    key_path = rf"{CONSENT_STORE_PATH}\{device_class}"
    try:
        key = winreg.OpenKey(root, key_path, 0, winreg.KEY_READ)
    except OSError:
        return None
    with key:
        if _values_in_use(
            _query_value(winreg, key, "LastUsedTimeStart"),
            _query_value(winreg, key, "LastUsedTimeStop"),
        ):
            return True
        index = 0
        while True:
            try:
                child_name = winreg.EnumKey(key, index)
            except OSError:
                break
            index += 1
            try:
                child = winreg.OpenKey(key, child_name, 0, winreg.KEY_READ)
            except OSError:
                continue
            with child:
                if _values_in_use(
                    _query_value(winreg, child, "LastUsedTimeStart"),
                    _query_value(winreg, child, "LastUsedTimeStop"),
                ):
                    return True
    return False


def _query_value(winreg, key, name):
    try:
        return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def read_privacy_status(
    *, winreg_module=None, build: int | None = None,
) -> PrivacyStatus:
    if build is None:
        build = windows_build_number()
    if (
        not isinstance(build, int)
        or isinstance(build, bool)
        or build < CONSENT_STORE_MIN_BUILD
    ):
        return PrivacyStatus(False)
    if winreg_module is None:
        if sys.platform != "win32":
            return PrivacyStatus(False)
        try:
            import winreg as winreg_module
        except ImportError:
            return PrivacyStatus(False)
    root = winreg_module.HKEY_CURRENT_USER
    try:
        camera = _class_in_use(winreg_module, root, "webcam")
        microphone = _class_in_use(winreg_module, root, "microphone")
    except (OSError, AttributeError):
        return PrivacyStatus(False)
    if camera is None and microphone is None:
        return PrivacyStatus(False)
    return PrivacyStatus(
        True,
        camera is True,
        microphone is True,
    )
