from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path

log = logging.getLogger(__name__)


DEFAULTS = {
    "island_enabled": True,
    "island_position": "top_center",
    "island_offset_dp": 8,
    "island_horizontal_offset_dp": 0,
    "island_open_on": "click",
    "island_close_delay_ms": 600,
    "island_peek_s": 3,
    "island_hide_fullscreen": True,
    "clipboard_sync_enabled": False,
    "clipboard_history_enabled": False,
    "lyrics_enabled": False,
    "weather_enabled": False,
    "update_check_enabled": False,
    "slideshow_enabled": False,
    "slideshow_interval_s": 300,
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
    "look_material": None,
    "look_roundness": None,
    "ui_reduce_motion": "system",
    "studio_geometry": "",
    "studio_last_page": "home",
    "island_scale": 100,
    "island_style": "float",
    "island_shape": "auto",
    "island_bar_volume": True,
    "island_bar_brightness": True,
    "island_idle_style": "compact",
    "island_tab_icons": "icons",
    "island_hover_delay_ms": 150,
    "island_modules": ["phone", "now", "system"],
}


def migrate_settings(values: dict) -> dict:
    migrated = deepcopy(DEFAULTS)
    migrated.update(deepcopy(values))
    migrated["settings_version"] = 3
    if migrated.get("ui_reduce_motion") not in {"system", "on", "off"}:
        migrated["ui_reduce_motion"] = "system"
    if not isinstance(migrated.get("island_modules"), list):
        migrated["island_modules"] = ["phone", "now", "system"]
    else:
        migrated["island_modules"] = [
            item for item in migrated["island_modules"]
            if item in {"phone", "now", "system"}
        ] or ["phone"]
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
    from ..ui.island.styles import STYLE_IDS
    if migrated.get("island_style") not in STYLE_IDS:
        migrated["island_style"] = "float"
    if migrated.get("island_shape") not in {"auto", "pill", "rounded", "notch"}:
        migrated["island_shape"] = "auto"
    for key in ("island_bar_volume", "island_bar_brightness"):
        if not isinstance(migrated.get(key), bool):
            migrated[key] = True
    horizontal = migrated.get("island_horizontal_offset_dp")
    if isinstance(horizontal, bool) or not isinstance(horizontal, int):
        migrated["island_horizontal_offset_dp"] = 0
    else:
        migrated["island_horizontal_offset_dp"] = max(
            -400, min(400, horizontal),
        )
    return migrated


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = deepcopy(DEFAULTS)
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
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def get(self, key: str):
        return self.data.get(key, deepcopy(DEFAULTS.get(key)))

    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self.data[key] = value
