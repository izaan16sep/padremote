from __future__ import annotations

from .base import AdapterResult, BaseAdapter


CURATED_MODS = (
    "taskbar-clock-customization",
    "windows-11-taskbar-styler",
)


class WindhawkAdapter(BaseAdapter):
    def apply_preset(self, preset: str) -> AdapterResult:
        if preset not in CURATED_MODS:
            return AdapterResult(False, "preset is not in the curated list")
        return AdapterResult(False, "Windhawk preset CLI action is not documented")

    def disable_all(self) -> AdapterResult:
        return AdapterResult(False, "Windhawk Disable all CLI action is not documented")
