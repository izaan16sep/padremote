from __future__ import annotations

import re
import subprocess
from collections.abc import Callable

from ..ui.metrics import WINGET_INSTALL_TIMEOUT_S, WINGET_VERIFY_TIMEOUT_S
from ..ui.strings import text
from .runner import Runner, RunResult
from .tool_rules import is_catalogue_winget_id, tool_winget_id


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


def install_command_text(package_id: str) -> str:
    return subprocess.list2cmdline(install_command(package_id))


def verify_command(package_id: str) -> list[str]:
    if not valid_package_id(package_id):
        raise ValueError("invalid winget package ID")
    return ["winget", "show", "--id", package_id, "-e"]


def verify_command_text(package_id: str) -> str:
    return subprocess.list2cmdline(verify_command(package_id))


def resolve_catalogue_package(
    package_or_tool_id: str, catalog_items: list[dict],
) -> str | None:
    """Resolve a catalogue tool ID or allowed package ID; None if outside catalogue."""
    if not is_catalogue_winget_id(package_or_tool_id, catalog_items):
        return None
    for item in catalog_items:
        if item.get("id") == package_or_tool_id:
            package = tool_winget_id(item)
            return package if valid_package_id(package) else None
    package = package_or_tool_id.strip()
    return package if valid_package_id(package) else None


class WingetInstaller:
    def __init__(self, runner: Runner | None = None) -> None:
        self.runner = runner or Runner()

    def verify_package(self, package_id: str) -> RunResult:
        if not valid_package_id(package_id):
            raise ValueError("invalid winget package ID")
        return self.runner.run(
            verify_command(package_id),
            timeout=WINGET_VERIFY_TIMEOUT_S,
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
            timeout=WINGET_INSTALL_TIMEOUT_S,
            output_callback=output_callback,
        )

    def command_text(self, package_id: str) -> str:
        return install_command_text(package_id)

    def run_install_flow(
        self,
        package_id: str,
        output_callback: Callable[[str], None],
        *,
        catalog_items: list[dict],
        tool_name: str = "",
        verify_timeout: float = WINGET_VERIFY_TIMEOUT_S,
        install_timeout: float = WINGET_INSTALL_TIMEOUT_S,
    ) -> tuple[bool, str]:
        """Verify and install on the CALLING worker thread with timeout and logs.

        Pure orchestration (no Qt): callers run this off the UI thread.
        """
        resolved = resolve_catalogue_package(package_id, catalog_items)
        label = tool_name or package_id
        if resolved is None:
            return False, text("install_refused").format(tool=label)
        try:
            verification = self.runner.run(
                verify_command(resolved), timeout=verify_timeout,
            )
        except subprocess.TimeoutExpired:
            return False, text("install_timeout").format(
                tool=label, seconds=int(verify_timeout),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            return False, text("install_verify_failed").format(
                tool=label, message=str(exc),
            )
        if verification.returncode != 0:
            detail = (verification.stderr or "").strip()
            return False, text("install_verify_failed").format(
                tool=label, message=detail or "winget show failed",
            )
        process = None
        try:
            process = self.install(resolved, output_callback)
            returncode = process.wait(timeout=install_timeout)
        except subprocess.TimeoutExpired:
            if process is not None:
                try:
                    process.kill()
                except (OSError, AttributeError):
                    pass
            return False, text("install_timeout").format(
                tool=label, seconds=int(install_timeout),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            return False, text("install_failed").format(tool=label, message=str(exc))
        if returncode == 0:
            return True, text("install_done").format(tool=label)
        return False, text("install_failed").format(
            tool=label, message=f"winget exited with code {returncode}",
        )
