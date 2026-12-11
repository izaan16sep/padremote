from __future__ import annotations

from .process_tool import ProcessToolAdapter


class GlazeWMAdapter(ProcessToolAdapter):
    def __init__(self, runner) -> None:
        super().__init__(runner, ["glazewm.exe", "start"],
                         ["glazewm.exe", "command", "wm-exit"])
