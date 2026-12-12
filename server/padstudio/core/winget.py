from __future__ import annotations

import re
import subprocess
from collections.abc import Callable

from .runner import Runner, RunResult


_WINGET_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


def valid_package_id(package_id: object) -> bool:
    return isinstance(package_id, str) and _WINGET_ID.fullmatch(package_id) is not None


def install_command(package_id: str) -> list[str]:
    if not valid_package_id(package_id):
        raise ValueError("invalid winget package ID")
    return [
        "winget", "install", "--id", package_id, "-e",
        "--accept-package-agreements", "--accept-source-agreements",
    ]


class WingetInstaller:
    def __init__(self, runner: Runner | None = None) -> None:
        self.runner = runner or Runner()

    def verify_package(self, package_id: str) -> RunResult:
        if not valid_package_id(package_id):
            raise ValueError("invalid winget package ID")
        return self.runner.run(
            ["winget", "show", "--id", package_id, "-e"],
            timeout=30.0,
        )

    def install(
        self, package_id: str, output_callback: Callable[[str], None]
    ) -> subprocess.Popen:
        command = install_command(package_id)
        start = getattr(self.runner, "start_streaming", None)
        if not callable(start):
            raise RuntimeError("live process output is unavailable")
        return start(
            command,
            timeout=600.0,
            output_callback=output_callback,
        )
