from __future__ import annotations

from .process_tool import ProcessToolAdapter


class ZebarAdapter(ProcessToolAdapter):
    def __init__(self, runner) -> None:
        super().__init__(runner, ["zebar.exe"], [])
