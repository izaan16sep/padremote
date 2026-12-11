from __future__ import annotations

import json
import re
from pathlib import Path


_ID_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_ALLOWED_MODS = {"ctrl", "alt", "shift", "win"}
_ALLOWED_KEYS = {
    "enter", "escape", "tab", "space", "backspace", "delete",
    "left", "right", "up", "down", "home", "end", "pageup", "pagedown",
}
_ALLOWED_KEYS.update(chr(code) for code in range(ord("a"), ord("z") + 1))
_ALLOWED_KEYS.update(str(code) for code in range(10))


class MacroStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        if not isinstance(value, list):
            return []
        result = []
        seen_ids = set()
        for item in value:
            if not isinstance(item, dict):
                continue
            macro_id = item.get("id")
            name = item.get("name")
            key = item.get("key")
            mods = item.get("mods", [])
            valid_mods = (
                isinstance(mods, list)
                and len(mods) <= len(_ALLOWED_MODS)
                and all(isinstance(mod, str) and mod in _ALLOWED_MODS for mod in mods)
                and len(set(mods)) == len(mods)
            )
            if (
                isinstance(macro_id, str)
                and _ID_RE.fullmatch(macro_id)
                and macro_id not in seen_ids
                and isinstance(name, str)
                and 1 <= len(name.strip()) <= 48
                and isinstance(key, str)
                and key.lower() in _ALLOWED_KEYS
                and valid_mods
            ):
                result.append({"id": macro_id, "name": name, "key": key.lower(),
                               "mods": mods})
                seen_ids.add(macro_id)
            if len(result) >= 32:
                break
        return result
