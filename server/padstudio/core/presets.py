from __future__ import annotations


class PresetSession:
    def __init__(self) -> None:
        self._active: dict[str, str] = {}

    def swap(self, tool_id: str, preset: str) -> str | None:
        if not tool_id or not preset:
            raise ValueError("tool and preset are required")
        previous = self._active.get(tool_id)
        self._active[tool_id] = preset
        return previous

    def restore(self, tool_id: str) -> str | None:
        return self._active.pop(tool_id, None)
