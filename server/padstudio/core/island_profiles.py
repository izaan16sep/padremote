from __future__ import annotations

import json
import logging
import os
import re
import secrets
from pathlib import Path

from ..ui.island.state import MODULES
from ..ui.island.styles import STYLE_IDS

log = logging.getLogger(__name__)

PROFILE_SCHEMA = 1
PROFILE_MAX_BYTES = 64 * 1024
PROFILE_MAX_FILES = 50
_PROFILE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_APP_NAME = re.compile(r"[^\\/:\x00-\x1f]{1,260}\Z")
PROFILE_KEYS = (
    "island_enabled",
    "island_edge", "island_align", "island_offset_dp",
    "island_offset_along_dp", "island_monitor", "island_locked",
    "island_size_preset", "island_scale", "island_shape",
    "island_visibility", "island_autohide_s", "island_hide_apps",
    "island_hide_fullscreen", "island_open_on", "island_close_delay_ms",
    "island_idle_style", "island_hover_delay_ms", "island_modules",
    "island_priority_mode", "island_style", "island_tab_icons", "island_blur",
    "island_smart_glass", "island_privacy_dots",
    "island_bar_volume", "island_bar_brightness",
)


class IslandProfileStore:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def list(self) -> list[dict]:
        items = []
        if not self.directory.is_dir():
            return items
        paths = sorted(self.directory.glob("*.json"))
        if len(paths) > PROFILE_MAX_FILES:
            log.warning(
                "Ignoring Island profiles beyond the profile limit of %s.",
                PROFILE_MAX_FILES,
            )
        for path in paths[:PROFILE_MAX_FILES]:
            try:
                profile = self._read(path)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                log.warning("Skipping invalid Island profile %s: %s", path.name, exc)
                continue
            items.append({
                "id": profile["id"],
                "name": profile["name"],
                "settings": profile["settings"],
            })
        return items

    def get(self, profile_id: str) -> dict | None:
        if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
            return None
        path = self.directory / f"{profile_id}.json"
        paths = sorted(self.directory.glob("*.json")) if self.directory.is_dir() else []
        if path not in paths[:PROFILE_MAX_FILES]:
            return None
        try:
            return self._read(path) if path.is_file() else None
        except (OSError, ValueError, TypeError, KeyError) as exc:
            log.warning("Could not load Island profile %s: %s", path.name, exc)
            return None

    def save(self, settings, name: str, profile_id: str | None = None) -> str:
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise ValueError("Profile name must contain 1 to 80 characters.")
        profile_id = profile_id or f"profile-{secrets.token_hex(6)}"
        if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
            raise ValueError("Profile id must be a lowercase identifier.")
        self._check_capacity(profile_id)
        values = {key: settings.get(key) for key in PROFILE_KEYS}
        profile = _validate_profile({
            "schema": PROFILE_SCHEMA,
            "id": profile_id,
            "name": name.strip(),
            "settings": values,
        })
        self._write(profile)
        return profile_id

    def save_current(self, settings, name: str, profile_id: str | None = None) -> str:
        return self.save(settings, name, profile_id)

    def apply(self, profile_id: str, settings) -> bool:
        profile = self.get(profile_id)
        if profile is None:
            return False
        settings.update_atomically(profile["settings"])
        return True

    def delete(self, profile_id: str) -> bool:
        if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
            return False
        path = self.directory / f"{profile_id}.json"
        if not path.is_file():
            return False
        path.unlink()
        return True

    def export_file(self, profile_id: str, path: Path) -> Path:
        profile = self.get(profile_id)
        if profile is None:
            raise KeyError(profile_id)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            profile, ensure_ascii=False, indent=2,
        ).encode("utf-8")
        if len(payload) > PROFILE_MAX_BYTES:
            raise ValueError("The Island profile is larger than 64 KB.")
        path.write_bytes(payload)
        return path

    def import_file(self, path: Path) -> dict:
        raw = Path(path).read_bytes()
        if len(raw) > PROFILE_MAX_BYTES:
            raise ValueError("The Island profile is larger than 64 KB.")
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("The Island profile is not valid UTF-8 JSON.") from exc
        profile = _validate_profile(value)
        profile_id = profile["id"]
        if (self.directory / f"{profile_id}.json").exists():
            profile_id = self._available_id(profile_id)
            profile["id"] = profile_id
        self._check_capacity(profile_id)
        self._write(profile)
        return profile

    def _read(self, path: Path) -> dict:
        raw = path.read_bytes()
        if len(raw) > PROFILE_MAX_BYTES:
            raise ValueError("The Island profile is larger than 64 KB.")
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("The Island profile is not valid UTF-8 JSON.") from exc
        profile = _validate_profile(value)
        if path.stem != profile["id"]:
            raise ValueError("The profile filename must match its id.")
        return profile

    def _write(self, profile: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{profile['id']}.json"
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        payload = json.dumps(
            profile, ensure_ascii=False, indent=2,
        ).encode("utf-8")
        if len(payload) > PROFILE_MAX_BYTES:
            raise ValueError("The Island profile is larger than 64 KB.")
        temporary.write_bytes(payload)
        temporary.replace(target)

    def _check_capacity(self, profile_id: str) -> None:
        if self.directory.exists() and (self.directory / f"{profile_id}.json").exists():
            return
        current = list(self.directory.glob("*.json")) if self.directory.exists() else []
        if len(current) >= PROFILE_MAX_FILES:
            raise ValueError("The Island profile limit is 50.")

    def _available_id(self, profile_id: str) -> str:
        for index in range(2, PROFILE_MAX_FILES + 1):
            candidate = f"{profile_id[:40]}-{index}"
            if not (self.directory / f"{candidate}.json").exists():
                return candidate
        raise ValueError("The Island profile limit is 50.")


def _validate_profile(value: object) -> dict:
    if not isinstance(value, dict) or value.get("schema") != PROFILE_SCHEMA:
        raise ValueError("Unsupported Island profile schema.")
    if set(value) != {"schema", "id", "name", "settings"}:
        raise ValueError("Island profile contains unsupported fields.")
    profile_id = value.get("id")
    name = value.get("name")
    settings = value.get("settings")
    if not isinstance(profile_id, str) or not _PROFILE_ID.fullmatch(profile_id):
        raise ValueError("Profile id must be a lowercase identifier.")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ValueError("Profile name must contain 1 to 80 characters.")
    legacy_keys = set(PROFILE_KEYS) - {"island_priority_mode"}
    if (
        not isinstance(settings, dict)
        or (
            set(settings) != set(PROFILE_KEYS)
            and set(settings) != legacy_keys
        )
    ):
        raise ValueError("Profile settings do not match the supported Island settings.")
    checked = dict(settings)
    checked.setdefault("island_priority_mode", "auto")
    bool_keys = {
        "island_enabled", "island_locked", "island_hide_fullscreen",
        "island_smart_glass", "island_privacy_dots", "island_bar_volume",
        "island_bar_brightness",
    }
    if any(not isinstance(checked[key], bool) for key in bool_keys):
        raise ValueError("Island profile contains an invalid switch value.")
    enums = {
        "island_edge": {"top", "right", "bottom", "left"},
        "island_align": {"start", "center", "end"},
        "island_size_preset": {"small", "medium", "large"},
        "island_shape": {"auto", "pill", "rounded", "notch"},
        "island_visibility": {"always", "auto_hide", "edge_reveal", "when_active"},
        "island_open_on": {"click", "hover"},
        "island_idle_style": {"compact", "minimal"},
        "island_style": set(STYLE_IDS),
        "island_tab_icons": {"icons", "labels"},
        "island_priority_mode": {"auto", "order"},
        "island_blur": {"off", "auto"},
    }
    for key, allowed in enums.items():
        if not isinstance(checked[key], str) or checked[key] not in allowed:
            raise ValueError(f"Island profile contains an invalid {key} value.")
    number_ranges = {
        "island_offset_dp": (0, 48),
        "island_offset_along_dp": (-800, 800),
        "island_scale": (75, 150),
        "island_autohide_s": (1, 3600),
        "island_close_delay_ms": (0, 5000),
        "island_hover_delay_ms": (0, 1000),
    }
    for key, (minimum, maximum) in number_ranges.items():
        number = checked[key]
        if isinstance(number, bool) or not isinstance(number, int) or not minimum <= number <= maximum:
            raise ValueError(f"Island profile contains an invalid {key} value.")
    monitor = checked["island_monitor"]
    if monitor != "primary" and (
        not isinstance(monitor, dict)
        or set(monitor) != {"name", "serial", "model"}
        or any(not isinstance(monitor[key], str) or len(monitor[key]) > 256 for key in monitor)
    ):
        raise ValueError("Island profile contains an invalid monitor.")
    modules = checked["island_modules"]
    if (
        not isinstance(modules, list)
        or not modules
        or len(modules) > len(MODULES)
        or any(not isinstance(item, str) or item not in MODULES for item in modules)
        or len(set(modules)) != len(modules)
    ):
        raise ValueError("Island profile contains invalid module settings.")
    hidden_apps = checked["island_hide_apps"]
    if (
        not isinstance(hidden_apps, list)
        or len(hidden_apps) > 128
        or any(
            not isinstance(name, str) or not _APP_NAME.fullmatch(name)
            for name in hidden_apps
        )
    ):
        raise ValueError("Island profile contains invalid hidden-app settings.")
    return {
        "schema": PROFILE_SCHEMA,
        "id": profile_id,
        "name": name.strip(),
        "settings": {key: checked[key] for key in PROFILE_KEYS},
    }
