from __future__ import annotations

import shutil
import subprocess

from .runner import Runner


EXECUTABLES = {
    "rainmeter": "Rainmeter.exe",
    "wallpaper_engine": "wallpaper64.exe",
    "lively": "lively.exe",
    "seelen": "seelen-ui.exe",
    "yasb": "yasb.exe",
    "zebar": "zebar.exe",
    "glazewm": "glazewm.exe",
    "komorebi": "komorebic.exe",
    "powertoys": "PowerToys.exe",
    "flow_launcher": "Flow.Launcher.exe",
    "windhawk": "windhawk.exe",
    "translucenttb": "TranslucentTB.exe",
}


def resolve_executable(executable: str) -> str | None:
    found = shutil.which(executable)
    if found is not None:
        return found
    from ..winapi.registry import find_app_executable

    return find_app_executable(executable)


class ToolManager:
    def __init__(self, runner: Runner | None = None) -> None:
        self.runner = runner or Runner()
        self._processes: dict[str, subprocess.Popen] = {}

    def detect(self, tool_id: str) -> bool:
        executable = EXECUTABLES.get(tool_id)
        if executable is None:
            return False
        return resolve_executable(executable) is not None

    def start(self, tool_id: str) -> tuple[bool, str]:
        executable = EXECUTABLES.get(tool_id)
        if executable is None:
            return False, "Unknown tool"
        process = self._processes.get(tool_id)
        if process is not None and process.poll() is None:
            return True, "Already running"
        resolved = resolve_executable(executable)
        if resolved is None:
            return False, f"{executable} was not detected as installed"
        try:
            self._processes[tool_id] = self.runner.start([resolved])
            return True, f"Started {tool_id}"
        except (OSError, ValueError) as exc:
            return False, f"{executable} could not be started: {exc}"

    def stop(self, tool_id: str) -> tuple[bool, str]:
        process = self._processes.get(tool_id)
        if process is None or process.poll() is not None:
            return False, "Tool was not started by padstudio"
        process.terminate()
        try:
            process.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            return False, "Tool did not stop in time"
        self._processes.pop(tool_id, None)
        return True, f"Stopped {tool_id}"

    def is_running(self, tool_id: str) -> bool:
        process = self._processes.get(tool_id)
        return process is not None and process.poll() is None
