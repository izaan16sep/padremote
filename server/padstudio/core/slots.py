from __future__ import annotations

SLOTS = (
    "shell_bar", "live_wallpaper", "desktop_widgets", "window_tiling",
    "system_mods", "launcher", "taskbar_effects", "island_overlay",
)


class SlotModel:
    def __init__(self) -> None:
        self.active = {slot: None for slot in SLOTS}
        self.active_widgets: list[str] = []

    def set(self, slot: str, tool_id: str | None) -> str | None:
        if slot not in SLOTS:
            raise KeyError(slot)
        if slot == "desktop_widgets":
            if tool_id is not None and tool_id not in self.active_widgets:
                self.active_widgets.append(tool_id)
            return None
        previous = self.active[slot]
        self.active[slot] = tool_id
        return previous

    def remove_widget(self, tool_id: str) -> bool:
        if tool_id not in self.active_widgets:
            return False
        self.active_widgets.remove(tool_id)
        return True
