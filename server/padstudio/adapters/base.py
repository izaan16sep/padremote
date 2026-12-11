from __future__ import annotations

from dataclasses import dataclass
from ..core.runner import Runner


@dataclass(frozen=True)
class AdapterResult:
    ok: bool
    message: str


class BaseAdapter:
    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def start(self) -> AdapterResult:
        return AdapterResult(False, "not implemented")

    def stop(self) -> AdapterResult:
        return AdapterResult(False, "not implemented")
