from __future__ import annotations

import ctypes
import sys


CF_UNICODETEXT = 13
SENSITIVE_CLIPBOARD_FORMATS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
)


def clipboard_is_sensitive(user32, kernel32) -> bool:
    """Skip password-manager items marked to stay out of Windows clipboard history."""
    user32.RegisterClipboardFormatW.argtypes = (ctypes.c_wchar_p,)
    user32.RegisterClipboardFormatW.restype = ctypes.c_uint
    user32.IsClipboardFormatAvailable.argtypes = (ctypes.c_uint,)
    user32.IsClipboardFormatAvailable.restype = ctypes.c_int
    for name in SENSITIVE_CLIPBOARD_FORMATS:
        clipboard_format = user32.RegisterClipboardFormatW(name)
        if not clipboard_format or not user32.IsClipboardFormatAvailable(clipboard_format):
            continue
        if name == "ExcludeClipboardContentFromMonitorProcessing":
            return True
        handle = user32.GetClipboardData(clipboard_format)
        if not handle:
            return True
        address = kernel32.GlobalLock(handle)
        if not address:
            return True
        try:
            if kernel32.GlobalSize(handle) < ctypes.sizeof(ctypes.c_uint32):
                return True
            value = ctypes.c_uint32.from_address(address).value
            if value == 0:
                return True
        finally:
            kernel32.GlobalUnlock(handle)
    return False


def read_text(max_chars: int) -> str | None:
    if sys.platform != "win32":
        raise RuntimeError("Clipboard access requires Windows")
    if max_chars < 1:
        raise ValueError("max_chars must be positive")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = (ctypes.c_void_p,)
    user32.OpenClipboard.restype = ctypes.c_int
    user32.GetClipboardData.argtypes = (ctypes.c_uint,)
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.argtypes = ()
    user32.CloseClipboard.restype = ctypes.c_int
    kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalUnlock.restype = ctypes.c_int
    kernel32.GlobalSize.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalSize.restype = ctypes.c_size_t

    if not user32.OpenClipboard(None):
        return None
    handle = None
    try:
        if clipboard_is_sensitive(user32, kernel32):
            return None
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        address = kernel32.GlobalLock(handle)
        if not address:
            return None
        try:
            size = kernel32.GlobalSize(handle)
            char_count = min(max_chars + 1, size // ctypes.sizeof(ctypes.c_wchar))
            if char_count <= 0:
                return ""
            return ctypes.wstring_at(address, char_count).split("\0", 1)[0][:max_chars]
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
