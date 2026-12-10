"""Windows Firewall rules for the TCP and UDP ports (Section 8, M7).

When the server runs as administrator it adds one inbound allow rule per port on the
Private and Public profiles, limited to LocalSubnet. When it does not run as
administrator it changes nothing: it returns the exact `netsh` commands, which the
console prints and the tray's QR window shows.
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys

from . import config

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def add_commands(tcp_port: int, udp_port: int) -> list[str]:
    """The two exact commands to type in an Administrator Command Prompt."""
    return [
        _add_command(config.FIREWALL_TCP_RULE, "TCP", tcp_port),
        _add_command(config.FIREWALL_UDP_RULE, "UDP", udp_port),
    ]


def _add_command(rule: str, protocol: str, port: int) -> str:
    return (
        f"netsh advfirewall firewall add rule name=\"{rule}\" "
        f"dir=in action=allow protocol={protocol} localport={port} "
        f"profile={config.FIREWALL_PROFILES} remoteip={config.FIREWALL_REMOTE_IP}"
    )


def _add_args(rule: str, protocol: str, port: int) -> list[str]:
    return [
        "netsh", "advfirewall", "firewall", "add", "rule",
        f"name={rule}", "dir=in", "action=allow", f"protocol={protocol}",
        f"localport={port}", f"profile={config.FIREWALL_PROFILES}",
        f"remoteip={config.FIREWALL_REMOTE_IP}",
    ]


def _show_args(rule: str) -> list[str]:
    return ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule}"]


def is_admin() -> bool:
    """True when this process can write firewall rules (Windows only)."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def ensure_rules(tcp_port: int, udp_port: int, dry_run: bool = False) -> list[str]:
    """Return one plain-words line per step, plus the commands when they are needed."""
    commands = add_commands(tcp_port, udp_port)
    if dry_run:
        return ["not changed (--dry-run). These are the rules a normal run needs:"] + commands
    if sys.platform != "win32":
        return ["skipped: not running on Windows"]

    if not is_admin():
        return [
            "not administrator, so nothing was changed. Run these two commands once "
            "in an Administrator Command Prompt (Windows key, type cmd, right-click "
            "Command Prompt, Run as administrator):",
        ] + commands

    lines: list[str] = []
    for rule, protocol, port in (
        (config.FIREWALL_TCP_RULE, "TCP", tcp_port),
        (config.FIREWALL_UDP_RULE, "UDP", udp_port),
    ):
        if _rule_exists(rule):
            lines.append(f"{rule} ({protocol} {port}) already allowed")
            continue
        code, output = _run(_add_args(rule, protocol, port))
        if code == 0:
            lines.append(f"{rule} ({protocol} {port}) allowed on private and public")
        else:
            lines.append(
                f"{rule} could not be added (netsh said: {_first_line(output)}); "
                "run these commands as administrator:"
            )
            lines.append(_add_command(rule, protocol, port))
    return lines


def _rule_exists(rule: str) -> bool:
    try:
        code, _ = _run(_show_args(rule))
        return code == 0
    except OSError:
        return False


def _run(args: list[str]) -> tuple[int, str]:
    """Run one short netsh command with a timeout; returns (exit code, output)."""
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=config.NETSH_TIMEOUT_S,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        # netsh missing, refused or hung: report it as a failure, never raise.
        return 1, str(exc)
    return completed.returncode, (completed.stdout or "") + (completed.stderr or "")


def _first_line(text: str) -> str:
    for line in text.splitlines():
        clean = line.strip()
        if clean:
            return clean[:160]
    return "no output"
