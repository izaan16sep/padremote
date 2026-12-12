from __future__ import annotations

import json
import platform
import zipfile
from pathlib import Path
from urllib.request import urlopen


def check_github_release(owner: str, repo: str, current_tag: str) -> str:
    if not owner or not repo or not current_tag:
        raise ValueError("release owner, repo and current tag are required")
    url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    with urlopen(url, timeout=10.0) as response:
        data = json.loads(response.read().decode("utf-8"))
    latest = data.get("tag_name")
    if not isinstance(latest, str) or not latest:
        return "unknown"
    return "available" if latest != current_tag else "current"


def export_diagnostics(
    destination: Path,
    *,
    log_path: Path,
    settings_path: Path,
    monitor_text: str,
    jitter_p99_ms: float,
    adapter_status: str,
    firewall_status: str,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        if log_path.exists():
            archive.write(log_path, "log.txt")
        if settings_path.exists():
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(settings, dict):
                for secret_key in (
                    "token", "pin", "password", "secret", "clipboard",
                    "typed_text",
                ):
                    settings.pop(secret_key, None)
                archive.writestr(
                    "settings.json",
                    json.dumps(settings, sort_keys=True, indent=2),
                )
        archive.writestr(
            "system.txt",
            "\n".join((
                f"platform={platform.platform()}",
                f"monitors={monitor_text}",
                f"jitter_p99_ms={jitter_p99_ms:.2f}",
                f"adapter_status={adapter_status}",
                f"firewall_status={firewall_status}",
            )),
        )
    return destination
