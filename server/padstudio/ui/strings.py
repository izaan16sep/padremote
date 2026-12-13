from __future__ import annotations

STRINGS = {
    "theme_import_rejected": "The imported look was rejected.",
    "theme_changed": "Look changed",
    "phone_connected": "Phone connected",
    "phone_waiting": "Waiting for phone",
    "server_unavailable": "Server not running",
    "nothing_playing": "Nothing playing",
    "kit_gallery": "Kit gallery",
}


def text(key: str) -> str:
    return STRINGS.get(key, key)
