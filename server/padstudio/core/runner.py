from __future__ import annotations

import subprocess
import sys
import threading
from collections.abc import Callable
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

    def start_streaming(
        self,
        argv: Sequence[str],
        timeout: float,
        output_callback: Callable[[str], None],
    ) -> subprocess.Popen:
        command = [str(value) for value in argv]
        if not command:
            raise ValueError("argv must not be empty")
        if timeout <= 0 or not callable(output_callback):
            raise ValueError("a positive timeout and output callback are required")
        process = subprocess.Popen(
            command,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        def read_output() -> None:
            if process.stdout is None:
                return
            for line in process.stdout:
                output_callback(line.rstrip("\r\n"))
            process.stdout.close()

        def enforce_timeout() -> None:
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                output_callback(f"Process timed out after {timeout:g} seconds.")

        threading.Thread(
            target=read_output, name="padstudio-process-output", daemon=True
        ).start()
        threading.Thread(
            target=enforce_timeout, name="padstudio-process-timeout", daemon=True
        ).start()
        return process
