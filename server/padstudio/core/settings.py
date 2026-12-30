from __future__ import annotations

import json
import logging
import os
from copy import deepcopy
from pathlib import Path

from ..ui.island.state import DEFAULT_MODULES, MODULES
from ..ui.metrics import (
    ISLAND_OFFSET_ALONG_MAX_DP,
    ISLAND_OFFSET_ALONG_MIN_DP,
    ISLAND_OFFSET_DP,
    ISLAND_OFFSET_MAX_DP,
    ISLAND_OFFSET_MIN_DP,
)

log = logging.getLogger(__name__)


DEFAULTS = {
    "island_enabled": True,
    "island_position": "top_center",
    "island_offset_dp": ISLAND_OFFSET_DP,
    "island_horizontal_offset_dp": 0,
    "island_edge": "top",
    "island_align": "center",
    "island_offset_along_dp": 0,
    "island_monitor": "primary",
    "island_locked": True,
    "island_size_preset": "medium",
    "island_open_on": "click",
    "island_close_delay_ms": 600,
    "island_peek_s": 3,
    "island_hide_fullscreen": True,
    "island_visibility": "always",
    "island_autohide_s": 5,
    "island_hide_apps": [],
    "island_hide_from_capture": False,
    "island_blur": "off",
    "island_smart_glass": True,
    "island_privacy_dots": True,
    "island_conflict_ignored": [],
    "game_mode": False,
    "game_mode_strip": False,
    "clipboard_sync_enabled": False,
    "clipboard_history_enabled": False,
    "island_clipboard_enabled": False,
    "island_timer_beep": False,
    "island_timer_preset_minutes": 5,
    "lyrics_enabled": False,
    "weather_enabled": False,
    "update_check_enabled": False,
    "slideshow_enabled": False,
    "slideshow_interval_s": 300,
    "wallpaper_fit": "fill",
    "wallpaper_monitor": "all",
    "smooth_guard_enabled": False,
    "island_autostart": False,
    "wallpaper_current_id": "",
    "wallpaper_paused": False,
    "tray_on": True,
    "performance_mode": True,
    "log_level": "INFO",
    "tcp_port": 48650,
    "udp_port": 48651,
    "settings_version": 3,
    "look_id": "midnight",
    "look_accent": None,
    "look_accent_source": None,
    "look_material": None,
    "look_roundness": None,
    "ui_reduce_motion": "system",
    "studio_geometry": "",
    "studio_last_page": "home",
    "studio_background": "ask",
    "island_scale": 100,
    "island_style": "float",
    "island_shape": "auto",
    "island_bar_volume": True,
    "island_bar_brightness": True,
    "island_idle_style": "compact",
    "island_tab_icons": "icons",
    "island_priority_mode": "auto",
    "island_hover_delay_ms": 150,
    "island_modules": list(DEFAULT_MODULES),
}

ISLAND_PLACEMENT_DEFAULTS = {
    "island_edge": "top",
    "island_align": "center",
    "island_offset_dp": ISLAND_OFFSET_DP,
    "island_offset_along_dp": 0,
    "island_monitor": "primary",
}


def migrate_settings(values: dict) -> dict:
    migrated = deepcopy(DEFAULTS)
    migrated.update(deepcopy(values))
    migrated["settings_version"] = 3
    if migrated.get("studio_background") not in {"ask", "yes", "no"}:
        migrated["studio_background"] = "ask"
    if migrated.get("log_level") not in {
        "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL",
    }:
        migrated["log_level"] = "INFO"
    if not isinstance(migrated.get("performance_mode"), bool):
        migrated["performance_mode"] = True
    legacy_positions = {
        "top_center": ("top", "center"),
        "top_left": ("top", "start"),
        "top_right": ("top", "end"),
        "bottom_center": ("bottom", "center"),
    }
    legacy_edge, legacy_align = legacy_positions.get(
        values.get("island_position"), ("top", "center"),
    )
    if "island_edge" not in values:
        migrated["island_edge"] = legacy_edge
    if "island_align" not in values:
        migrated["island_align"] = legacy_align
    if "island_offset_along_dp" not in values:
        old_offset = values.get("island_horizontal_offset_dp", 0)
        migrated["island_offset_along_dp"] = (
            old_offset if isinstance(old_offset, int) and not isinstance(old_offset, bool)
            else 0
        )
    if migrated.get("island_edge") not in {"top", "right", "bottom", "left"}:
        migrated["island_edge"] = "top"
    if migrated.get("island_align") not in {"start", "center", "end"}:
        migrated["island_align"] = "center"
    if migrated.get("island_monitor") != "primary":
        monitor = migrated.get("island_monitor")
        if (
            not isinstance(monitor, dict)
            or any(not isinstance(monitor.get(key), str) for key in ("name", "serial", "model"))
        ):
            migrated["island_monitor"] = "primary"
        else:
            migrated["island_monitor"] = {
                key: monitor[key] for key in ("name", "serial", "model")
            }
    if not isinstance(migrated.get("island_locked"), bool):
        migrated["island_locked"] = True
    if migrated.get("island_size_preset") not in {"small", "medium", "large"}:
        migrated["island_size_preset"] = "medium"
    edge_offset = migrated.get("island_offset_dp")
    if isinstance(edge_offset, bool) or not isinstance(edge_offset, int):
        migrated["island_offset_dp"] = ISLAND_OFFSET_DP
    else:
        migrated["island_offset_dp"] = max(
            ISLAND_OFFSET_MIN_DP, min(ISLAND_OFFSET_MAX_DP, edge_offset),
        )
    if migrated.get("ui_reduce_motion") not in {"system", "on", "off"}:
        migrated["ui_reduce_motion"] = "system"
    if migrated.get("wallpaper_fit") not in {
        "fill", "fit", "stretch", "tile", "center", "span",
    }:
        migrated["wallpaper_fit"] = DEFAULTS["wallpaper_fit"]
    if not isinstance(migrated.get("wallpaper_monitor"), str) or not migrated.get("wallpaper_monitor"):
        migrated["wallpaper_monitor"] = DEFAULTS["wallpaper_monitor"]
    if migrated.get("look_accent_source") not in {
        None, "fixed", "album", "wallpaper",
    }:
        migrated["look_accent_source"] = None
    if not isinstance(migrated.get("island_modules"), list):
        migrated["island_modules"] = list(DEFAULT_MODULES)
    else:
        migrated["island_modules"] = [
            item for item in migrated["island_modules"]
            if item in MODULES
        ] or [DEFAULT_MODULES[0]]
    scale = migrated.get("island_scale")
    if isinstance(scale, bool) or not isinstance(scale, int):
        migrated["island_scale"] = 100
    else:
        migrated["island_scale"] = max(75, min(150, scale))
    hover = migrated.get("island_hover_delay_ms")
    if isinstance(hover, bool) or not isinstance(hover, int):
        migrated["island_hover_delay_ms"] = 150
    else:
        migrated["island_hover_delay_ms"] = max(0, min(1000, hover))
    if migrated.get("island_idle_style") not in {"compact", "minimal"}:
        migrated["island_idle_style"] = "compact"
    if migrated.get("island_tab_icons") not in {"icons", "labels"}:
        migrated["island_tab_icons"] = "icons"
    if migrated.get("island_priority_mode") not in {"auto", "order"}:
        migrated["island_priority_mode"] = "auto"
    if migrated.get("island_visibility") not in {
        "always", "auto_hide", "edge_reveal", "when_active",
    }:
        migrated["island_visibility"] = "always"
    autohide = migrated.get("island_autohide_s")
    if isinstance(autohide, bool) or not isinstance(autohide, int):
        migrated["island_autohide_s"] = 5
    else:
        migrated["island_autohide_s"] = max(1, min(3600, autohide))
    for key in ("island_hide_apps", "island_conflict_ignored"):
        names = migrated.get(key)
        if not isinstance(names, list):
            migrated[key] = []
            continue
        clean = []
        seen = set()
        for name in names:
            if (
                not isinstance(name, str)
                or not name
                or "/" in name
                or "\\" in name
                or name in {".", ".."}
            ):
                continue
            folded = name.casefold()
            if folded not in seen:
                clean.append(name)
                seen.add(folded)
        migrated[key] = clean
    for key in (
        "island_hide_from_capture", "island_privacy_dots",
        "island_smart_glass", "game_mode", "game_mode_strip",
    ):
        if not isinstance(migrated.get(key), bool):
            migrated[key] = DEFAULTS[key]
    if migrated.get("island_blur") not in {"off", "auto"}:
        migrated["island_blur"] = "off"
    from ..ui.island.styles import STYLE_IDS
    if migrated.get("island_style") not in STYLE_IDS:
        migrated["island_style"] = "float"
    if migrated.get("island_shape") not in {"auto", "pill", "rounded", "notch"}:
        migrated["island_shape"] = "auto"
    for key in (
        "island_bar_volume", "island_bar_brightness",
        "island_clipboard_enabled", "island_timer_beep",
    ):
        if not isinstance(migrated.get(key), bool):
            migrated[key] = False if key in {
                "island_clipboard_enabled", "island_timer_beep",
            } else True
    preset = migrated.get("island_timer_preset_minutes")
    if isinstance(preset, bool) or not isinstance(preset, int):
        migrated["island_timer_preset_minutes"] = 5
    else:
        migrated["island_timer_preset_minutes"] = max(1, min(1440, preset))
    horizontal = migrated.get("island_horizontal_offset_dp")
    if isinstance(horizontal, bool) or not isinstance(horizontal, int):
        migrated["island_horizontal_offset_dp"] = 0
    else:
        migrated["island_horizontal_offset_dp"] = max(
            -400, min(400, horizontal),
        )
    along = migrated.get("island_offset_along_dp")
    if isinstance(along, bool) or not isinstance(along, int):
        migrated["island_offset_along_dp"] = 0
    else:
        migrated["island_offset_along_dp"] = max(
            ISLAND_OFFSET_ALONG_MIN_DP,
            min(ISLAND_OFFSET_ALONG_MAX_DP, along),
        )
    return migrated


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = deepcopy(DEFAULTS)
        self.run_overrides: dict = {}
        self.load()

    def load(self) -> dict:
        if self.path.exists():
            try:
                values = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(values, dict):
                    self.data = migrate_settings(values)
                else:
                    log.warning("Settings file contains invalid JSON data; using defaults.")
                    self.data = deepcopy(DEFAULTS)
            except (json.JSONDecodeError, OSError):
                log.warning("Settings file is corrupt or unreadable; using defaults.")
                self.data = deepcopy(DEFAULTS)
        else:
            self.data = migrate_settings({})
        self.data = migrate_settings(self.data)
        return deepcopy(self.data)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(
            f".{self.path.name}.{os.getpid()}.{id(self)}.tmp"
        )
        temporary.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def update_atomically(self, values: dict) -> dict:
        """Merge selected keys from the latest file before atomically saving."""
        if any(key not in DEFAULTS for key in values):
            unknown = next(key for key in values if key not in DEFAULTS)
            raise KeyError(unknown)
        self.load()
        self.data.update(deepcopy(values))
        self.data = migrate_settings(self.data)
        self.save()
        return deepcopy(self.data)

    def get(self, key: str):
        if key in self.run_overrides:
            return deepcopy(self.run_overrides[key])
        return self.data.get(key, deepcopy(DEFAULTS.get(key)))

    def set_run_overrides(self, values: dict) -> None:
        self.run_overrides = deepcopy(values)

    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self.data[key] = value


def reset_island_position(settings: SettingsStore) -> dict:
    return settings.update_atomically(ISLAND_PLACEMENT_DEFAULTS)
