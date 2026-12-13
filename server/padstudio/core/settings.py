from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path


DEFAULTS = {
    "island_enabled": True,
    "island_position": "top_center",
    "island_offset_dp": 8,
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
}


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
                    self.data.update(values)
            except (json.JSONDecodeError, OSError):
                pass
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
