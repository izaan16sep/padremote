from __future__ import annotations

from .tool_manager import EXECUTABLES


SLOT_GROUPS = (
    ("live_wallpaper", "tools_group_live_wallpaper"),
    ("shell_bar", "tools_group_shell_bar"),
    ("desktop_widgets", "tools_group_desktop_widgets"),
    ("system_mods", "tools_group_system_mods"),
    ("window_tiling", "tools_group_window_tiling"),
    ("launcher", "tools_group_launcher"),
    ("taskbar_effects", "tools_group_taskbar_effects"),
    ("island_overlay", "tools_group_island_overlay"),
)

TOOL_DESCRIPTIONS = {
    "seelen": "tool_desc_seelen",
    "yasb": "tool_desc_yasb",
    "zebar": "tool_desc_zebar",
    "rainmeter": "tool_desc_rainmeter",
    "wallpaper_engine": "tool_desc_wallpaper_engine",
    "lively": "tool_desc_lively",
    "windhawk": "tool_desc_windhawk",
    "glazewm": "tool_desc_glazewm",
    "komorebi": "tool_desc_komorebi",
    "powertoys": "tool_desc_powertoys",
    "flow_launcher": "tool_desc_flow_launcher",
    "translucenttb": "tool_desc_translucenttb",
    "padremote_island": "tool_desc_padremote_island",
}

TOOL_ICONS = {
    "seelen": "layout-grid",
    "yasb": "sliders-horizontal",
    "zebar": "app-window",
    "rainmeter": "palette",
    "wallpaper_engine": "image",
    "lively": "play",
    "windhawk": "wrench",
    "glazewm": "app-window",
    "komorebi": "app-window",
    "powertoys": "settings",
    "flow_launcher": "circle-dot",
    "translucenttb": "palette",
    "padremote_island": "circle-dot",
}

# Verified package IDs carried by the legacy Tools page plus official winget IDs
# for the remaining catalogue entries. Every install still runs winget show first.
TOOL_WINGET_IDS = {
    "rainmeter": "Rainmeter.Rainmeter",
    "lively": "LivelyWallpaper.Lively",
    "powertoys": "Microsoft.PowerToys",
    "flow_launcher": "Flow-Launcher.Flow-Launcher",
    "seelen": "Seelen.SeelenUI",
    "yasb": "AmN.yasb",
    "zebar": "glzr-io.zebar",
    "glazewm": "glzr-io.glazewm",
    "komorebi": "LGUG2Z.komorebi",
    "windhawk": "RamenSoftware.Windhawk",
    "translucenttb": "TranslucentTB.TranslucentTB",
}

# Adapters with a documented CLI stop action (ProcessToolAdapter stop_argv or
# Wallpaper Engine's documented -control stop). Others close from the PC UI.
ADAPTER_STOP_ARGV = {
    "glazewm": ["glazewm.exe", "command", "wm-exit"],
    "komorebi": ["komorebic.exe", "stop"],
}

LEGACY_WINGET_PRESETS = (
    "Rainmeter.Rainmeter",
    "LivelyWallpaper.Lively",
    "Microsoft.PowerToys",
    "Flow-Launcher.Flow-Launcher",
    "Seelen.SeelenUI",
)


def has_documented_stop(tool_id: str, tool_manager=None) -> bool:
    if tool_id in ADAPTER_STOP_ARGV or tool_id == "wallpaper_engine":
        return True
    # A process started by this Studio instance can be terminated by its handle.
    if tool_manager is not None and tool_manager.is_running(tool_id):
        return True
    return False


def tool_winget_id(item: dict) -> str | None:
    value = item.get("winget")
    if isinstance(value, str) and value:
        return value
    return TOOL_WINGET_IDS.get(str(item.get("id", "")))


def allowed_winget_ids(catalog_items: list[dict]) -> set[str]:
    ids: set[str] = set()
    for item in catalog_items:
        package = tool_winget_id(item)
        if package:
            ids.add(package)
    return ids


def is_catalogue_winget_id(package_id: str, catalog_items: list[dict]) -> bool:
    if not isinstance(package_id, str) or not package_id.strip():
        return False
    candidate = package_id.strip()
    if candidate in {item.get("id") for item in catalog_items}:
        return True
    return candidate in allowed_winget_ids(catalog_items)


def status_from_flags(installed: bool, running: bool) -> str:
    if running:
        return "running"
    return "installed" if installed else "not_installed"


def primary_action_for_state(
    state: str, *, can_stop: bool = True, supports_start: bool = True,
    tool_id: str | None = None,
) -> tuple[str, str, bool]:
    """Return (action_id, label_string_key, enabled) for a tool state.

    Never returns a Start action for an uninstalled tool (C-table test).
    """
    if tool_id == "padremote_island":
        return "open_settings", "tool_action_open_settings", True
    if state == "not_installed":
        return "install", "tool_action_install", True
    if state == "installed":
        if supports_start:
            return "start", "tool_action_start", True
        return "open_settings", "tool_action_open_settings", True
    if state == "running":
        if can_stop:
            return "stop", "tool_action_stop", True
        return "open_settings", "tool_action_open_settings", True
    if state == "error":
        return "open_settings", "tool_action_open_settings", True
    raise ValueError(f"unknown tool state: {state!r}")


def supports_start(tool_id: str) -> bool:
    return tool_id in EXECUTABLES


TOOL_PROCESS_NAMES = {
    "komorebi": ("komorebi.exe", "komorebic.exe"),
}


def candidate_process_names(tool_id: str) -> tuple[str, ...]:
    if tool_id in TOOL_PROCESS_NAMES:
        return TOOL_PROCESS_NAMES[tool_id]
    executable = EXECUTABLES.get(tool_id)
    return (executable,) if executable else ()


def collect_tool_status(
    tool_ids: list[str], tool_manager, *,
    island_enabled: bool = False, running_names_reader=None,
) -> dict[str, dict]:
    """Worker-side status probe; never call on the UI thread (R31)."""
    if running_names_reader is None:
        from ..winapi.processes import running_executable_names
        running_names_reader = running_executable_names
    all_names = {
        name.lower()
        for tool_id in tool_ids if tool_id != "padremote_island"
        for name in candidate_process_names(tool_id)
    }
    try:
        running_set = set(running_names_reader(all_names)) if all_names else set()
    except Exception:
        running_set = set()
    results: dict[str, dict] = {}
    for tool_id in tool_ids:
        if tool_id == "padremote_island":
            results[tool_id] = {
                "installed": True, "running": bool(island_enabled), "error": "",
            }
            continue
        names = candidate_process_names(tool_id)
        try:
            installed = bool(tool_manager.detect(tool_id))
            error = ""
        except Exception as exc:
            installed = False
            error = str(exc)
        running = bool(tool_manager.is_running(tool_id)) or any(
            name.lower() in running_set for name in names
        )
        if running:
            installed = True
        results[tool_id] = {
            "installed": installed, "running": running, "error": error,
        }
    return results
