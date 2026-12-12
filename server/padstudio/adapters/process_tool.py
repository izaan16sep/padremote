from __future__ import annotations

from .base import AdapterResult, BaseAdapter


class ProcessToolAdapter(BaseAdapter):
    def __init__(self, runner, start_argv: list[str], stop_argv: list[str]) -> None:
        super().__init__(runner)
        self.start_argv = start_argv
        self.stop_argv = stop_argv

    def start(self) -> AdapterResult:
        return self._run(self.start_argv, "start")

    def stop(self) -> AdapterResult:
        if not self.stop_argv:
            return AdapterResult(
                False, "stop command is unavailable; no documented CLI action"
            )
        return self._run(self.stop_argv, "stop")

    def _run(self, argv: list[str], action: str) -> AdapterResult:
        result = self.runner.run(argv, timeout=20.0)
        return AdapterResult(
            result.returncode == 0,
            f"{action} completed"
            if result.returncode == 0
            else result.stderr or f"{action} failed (exit code {result.returncode})",
        )
