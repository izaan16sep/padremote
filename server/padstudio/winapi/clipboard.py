from __future__ import annotations

import ctypes
import sys


CF_UNICODETEXT = 13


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
