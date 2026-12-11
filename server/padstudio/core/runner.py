from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class RunResult:
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


class Runner:
    def start(self, argv: Sequence[str], timeout: float = 20.0):
        command = [str(value) for value in argv]
        if not command:
            raise ValueError("argv must not be empty")
        return subprocess.Popen(command, shell=False)

    def run(self, argv: Sequence[str], timeout: float = 20.0) -> RunResult:
        command = [str(value) for value in argv]
        if not command:
            raise ValueError("argv must not be empty")
        completed = subprocess.run(
            command,
            shell=False,
            timeout=timeout,
            capture_output=True,
            text=True,
            check=False,
        )
        return RunResult(tuple(command), completed.returncode,
                         completed.stdout, completed.stderr)
