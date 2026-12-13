from __future__ import annotations

import ctypes
import sys


ERROR_INSUFFICIENT_BUFFER = 122
APPMODEL_ERROR_NO_PACKAGE = 15700


def current_package_identity(kernel32=None) -> str | None:
    if sys.platform != "win32" and kernel32 is None:
        return None
    if kernel32 is None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_name = kernel32.GetCurrentPackageFullName
    get_name.argtypes = (
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p,
    )
    get_name.restype = ctypes.c_long
    length = ctypes.c_uint32(0)
    result = get_name(ctypes.byref(length), None)
    if result == APPMODEL_ERROR_NO_PACKAGE:
        return None
    if result != ERROR_INSUFFICIENT_BUFFER or length.value == 0:
        raise OSError(result, "Could not determine Windows package identity")
    name = ctypes.create_unicode_buffer(length.value)
    result = get_name(ctypes.byref(length), name)
    if result != 0:
        raise OSError(result, "Could not read Windows package identity")
    return name.value


def island_notification_verdict(kernel32=None) -> str:
    try:
        identity = current_package_identity(kernel32)
    except (OSError, AttributeError) as exc:
        return f"Notification access could not be checked: {exc}"
    if identity is None:
        return (
            "Notification mirroring is unavailable in this unpackaged build: "
            "Windows UserNotificationListener requires package identity and user consent."
        )
    return (
        "Notification access requires a separate user-consent proof in a packaged build. "
        f"Current package: {identity}"
    )


def quick_controls_verdict() -> str:
    return (
        "Wi-Fi and Bluetooth quick controls are unavailable: Studio does not use "
        "undocumented Windows interfaces or modify system settings outside the guard."
    )
