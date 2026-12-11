from __future__ import annotations

import sys


_PERSONALIZE_PATH = (
    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
)
_DWM_PATH = r"Software\Microsoft\Windows\DWM"


def _require_windows() -> None:
    if sys.platform != "win32":
        raise OSError("Windows settings are only available on Windows")


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [
        wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
    ]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT,
    ]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
    ]
    user32.SendMessageTimeoutW.restype = wintypes.LPARAM
    return user32


def read_theme() -> dict[str, int | None]:
    _require_windows()
    import winreg

    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _PERSONALIZE_PATH, 0, winreg.KEY_QUERY_VALUE
        )
    except FileNotFoundError:
        return {"AppsUseLightTheme": None, "SystemUsesLightTheme": None}
    values = {}
    with key:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            try:
                values[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                values[name] = None
    return values


def set_theme(dark: bool) -> bool:
    _require_windows()
    import winreg

    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _PERSONALIZE_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            value = 0 if dark else 1
            winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, value)
        _broadcast_theme_change()
        return True
    except OSError:
        return False


def restore_theme(values: object) -> bool:
    _require_windows()
    import winreg

    if not isinstance(values, dict):
        return False
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _PERSONALIZE_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                value = values.get(name)
                if value is None:
                    try:
                        winreg.DeleteValue(key, name)
                    except FileNotFoundError:
                        pass
                elif isinstance(value, int) and not isinstance(value, bool):
                    winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
                else:
                    return False
        _broadcast_theme_change()
        return True
    except OSError:
        return False


def read_accent_color() -> int | None:
    _require_windows()
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _DWM_PATH, 0, winreg.KEY_QUERY_VALUE
        ) as key:
            return winreg.QueryValueEx(key, "AccentColor")[0]
    except FileNotFoundError:
        return None


def set_accent_color_rgb(red: int, green: int, blue: int) -> bool:
    _require_windows()
    import winreg

    if any(isinstance(value, bool) or not isinstance(value, int)
           for value in (red, green, blue)):
        return False
    red, green, blue = (max(0, min(255, value)) for value in (red, green, blue))
    value = (255 << 24) | (blue << 16) | (green << 8) | red
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _DWM_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, "AccentColor", 0, winreg.REG_DWORD, value)
        _broadcast_theme_change()
        return True
    except OSError:
        return False


def restore_accent_color(value: object) -> bool:
    _require_windows()
    import winreg

    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _DWM_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if value is None:
                try:
                    winreg.DeleteValue(key, "AccentColor")
                except FileNotFoundError:
                    pass
            elif isinstance(value, int) and not isinstance(value, bool):
                winreg.SetValueEx(key, "AccentColor", 0, winreg.REG_DWORD, value)
            else:
                return False
        _broadcast_theme_change()
        return True
    except OSError:
        return False


def read_desktop_icons_visible() -> bool:
    _require_windows()

    user32 = _user32()
    progman = user32.FindWindowW("Progman", None)
    worker = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if not worker:
        raise OSError("Could not find the Windows desktop icon view")
    return bool(user32.IsWindowVisible(worker))


def set_desktop_icons_visible(visible: bool) -> bool:
    _require_windows()

    user32 = _user32()
    progman = user32.FindWindowW("Progman", None)
    worker = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if not worker:
        return False
    user32.ShowWindow(worker, 5 if visible else 0)
    return bool(user32.IsWindowVisible(worker)) is visible


def read_taskbar_visible() -> bool:
    _require_windows()

    user32 = _user32()
    taskbar = user32.FindWindowW("Shell_TrayWnd", None)
    if not taskbar:
        raise OSError("Could not find the Windows taskbar")
    return bool(user32.IsWindowVisible(taskbar))


def set_taskbar_visible(visible: bool) -> bool:
    _require_windows()

    user32 = _user32()
    taskbar = user32.FindWindowW("Shell_TrayWnd", None)
    if not taskbar:
        return False
    user32.ShowWindow(taskbar, 5 if visible else 0)
    return bool(user32.IsWindowVisible(taskbar)) is visible


def read_wallpaper() -> str:
    _require_windows()
    import ctypes

    buffer = ctypes.create_unicode_buffer(260)
    user32 = _user32()
    if not user32.SystemParametersInfoW(
        0x0073, len(buffer), ctypes.cast(buffer, ctypes.c_void_p), 0
    ):
        raise OSError("Could not read the current Windows wallpaper")
    return buffer.value


def set_wallpaper(path: str) -> bool:
    _require_windows()
    import ctypes

    buffer = ctypes.create_unicode_buffer(path)
    return bool(_user32().SystemParametersInfoW(
        20, 0, ctypes.cast(buffer, ctypes.c_void_p), 0x01 | 0x02,
    ))


def _broadcast_theme_change() -> None:
    import ctypes

    from ctypes import wintypes

    result = ctypes.c_size_t()
    parameter = ctypes.create_unicode_buffer("ImmersiveColorSet")
    _user32().SendMessageTimeoutW(
        wintypes.HWND(-1), 0x001A, 0,
        ctypes.addressof(parameter), 0x0002, 1000, ctypes.byref(result),
    )
