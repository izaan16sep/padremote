from __future__ import annotations

import json
from pathlib import Path


class ToolCatalog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        if not isinstance(value, list):
            return []
        allowed_slots = {
            "shell_bar", "live_wallpaper", "desktop_widgets", "window_tiling",
            "system_mods", "launcher", "taskbar_effects", "island_overlay",
        }
        valid = []
        for item in value:
            if not isinstance(item, dict):
                continue
            tool_id = item.get("id")
            name = item.get("name")
            slot = item.get("slot")
            if (
                isinstance(tool_id, str)
                and isinstance(name, str)
                and isinstance(slot, str)
                and slot in allowed_slots
            ):
                valid.append(item)
        return valid
