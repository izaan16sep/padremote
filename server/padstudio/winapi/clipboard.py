from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable


CF_UNICODETEXT = 13
WM_CLIPBOARDUPDATE = 0x031D
WM_QUIT = 0x0012
HWND_MESSAGE = -3
GMEM_MOVEABLE = 0x0002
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


def write_text(text: str) -> bool:
    """Copy *text* back to the Windows clipboard (never types anything)."""
    if not isinstance(text, str) or not text:
        return False
    if sys.platform != "win32":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = (ctypes.c_void_p,)
    user32.OpenClipboard.restype = ctypes.c_int
    user32.EmptyClipboard.restype = ctypes.c_int
    user32.SetClipboardData.argtypes = (ctypes.c_uint, ctypes.c_void_p)
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.restype = ctypes.c_int
    kernel32.GlobalAlloc.argtypes = (ctypes.c_uint, ctypes.c_size_t)
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalUnlock.restype = ctypes.c_int
    size = (len(text) + 1) * ctypes.sizeof(ctypes.c_wchar)
    if not user32.OpenClipboard(None):
        return False
    handle = None
    try:
        if not user32.EmptyClipboard():
            return False
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not handle:
            return False
        address = kernel32.GlobalLock(handle)
        if not address:
            return False
        try:
            source = ctypes.create_unicode_buffer(text)
            ctypes.memmove(address, source, size)
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            return False
        handle = None
        return True
    finally:
        user32.CloseClipboard()


class ClipboardListener:
    """Event-driven clipboard watcher using AddClipboardFormatListener.

    ``on_text(text)`` is called from the listener's own thread for each
    non-excluded Unicode text change. The caller marshals to its UI thread.
    """

    def __init__(
        self,
        on_text: Callable[[str], None],
        *,
        max_chars: int = 2000,
        platform: str | None = None,
    ) -> None:
        self._on_text = on_text
        self._max_chars = max(1, int(max_chars))
        self._platform = sys.platform if platform is None else platform
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd = None
        self._started = False

    def start(self) -> bool:
        if self._platform != "win32":
            return False
        if self._thread is not None and self._thread.is_alive():
            return self._started
        self._ready.clear()
        self._stop.clear()
        self._started = False
        self._thread = threading.Thread(
            target=self._run,
            name="padstudio-clipboard-watch",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(2.0)
        return self._started

    def stop(self) -> None:
        self._stop.set()
        hwnd = self._hwnd
        if hwnd and self._platform == "win32":
            try:
                sender = ctypes.windll.user32.PostMessageW
                sender.argtypes = (
                    ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                    ctypes.c_ssize_t,
                )
                sender(hwnd, WM_QUIT, 0, 0)
            except Exception:
                pass
        thread = self._thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(2.0)

    def _run(self) -> None:
        hwnd = None
        added = False
        try:
            if self._platform != "win32":
                return
            user32 = ctypes.windll.user32
            user32.CreateWindowExW.argtypes = (
                ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p,
                ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_void_p,
            )
            user32.CreateWindowExW.restype = ctypes.c_void_p
            user32.AddClipboardFormatListener.argtypes = (ctypes.c_void_p,)
            user32.AddClipboardFormatListener.restype = ctypes.c_int
            user32.RemoveClipboardFormatListener.argtypes = (ctypes.c_void_p,)
            user32.DestroyWindow.argtypes = (ctypes.c_void_p,)
            user32.GetMessageW.argtypes = (
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
            )
            user32.GetMessageW.restype = ctypes.c_int
            hwnd = user32.CreateWindowExW(
                0, "STATIC", "PadRemoteClipboard", 0, 0, 0, 0, 0,
                HWND_MESSAGE, None, None, None,
            )
            if not hwnd:
                return
            self._hwnd = hwnd
            added = bool(user32.AddClipboardFormatListener(hwnd))
            if not added:
                return
            self._started = True
        except Exception:
            self._started = False
        finally:
            self._ready.set()
        try:
            if not added:
                return
            user32 = ctypes.windll.user32

            class _MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_size_t),
                    ("lParam", ctypes.c_ssize_t),
                    ("time", ctypes.c_uint32),
                    ("pt_x", ctypes.c_long),
                    ("pt_y", ctypes.c_long),
                ]

            msg = _MSG()
            while not self._stop.is_set():
                result = user32.GetMessageW(
                    ctypes.byref(msg), None, 0, 0,
                )
                if result <= 0:
                    break
                if msg.message == WM_CLIPBOARDUPDATE:
                    try:
                        value = read_text(self._max_chars)
                    except Exception:
                        value = None
                    if value:
                        try:
                            self._on_text(value)
                        except Exception:
                            pass
        finally:
            try:
                if added and hwnd:
                    ctypes.windll.user32.RemoveClipboardFormatListener(hwnd)
                if hwnd:
                    ctypes.windll.user32.DestroyWindow(hwnd)
            except Exception:
                pass
            self._hwnd = None
