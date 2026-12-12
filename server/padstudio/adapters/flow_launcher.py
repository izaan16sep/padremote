from __future__ import annotations

from .process_tool import ProcessToolAdapter


class FlowLauncherAdapter(ProcessToolAdapter):
    def __init__(self, runner) -> None:
        super().__init__(runner, ["Flow.Launcher.exe"], [])
