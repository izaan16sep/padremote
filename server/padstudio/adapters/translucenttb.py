from __future__ import annotations

from .process_tool import ProcessToolAdapter


class TranslucentTBAdapter(ProcessToolAdapter):
    def __init__(self, runner) -> None:
        super().__init__(runner, ["TranslucentTB.exe"], [])
