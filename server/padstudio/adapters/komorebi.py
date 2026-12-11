from __future__ import annotations

from .base import AdapterResult
from .process_tool import ProcessToolAdapter


class KomorebiAdapter(ProcessToolAdapter):
    def __init__(self, runner) -> None:
        super().__init__(runner, ["komorebic.exe", "start"],
                         ["komorebic.exe", "stop"])

    def reload(self):
        result = self.runner.run(["komorebic.exe", "reload-configuration"], timeout=20.0)
        return AdapterResult(
            result.returncode == 0,
            "reload completed"
            if result.returncode == 0
            else result.stderr or f"reload failed (exit code {result.returncode})",
        )
