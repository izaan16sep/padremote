from __future__ import annotations

from typing import Callable


_COMMANDS = frozenset({
    "scene", "toggle", "look", "profile", "state", "raise", "quit",
})
_TOGGLES = frozenset({
    "island", "mute", "dark_mode", "desktop_icons",
    "taskbar_hide", "wallpaper_pause",
})


class StudioCommandDispatcher:
    def __init__(
        self,
        scene_store,
        look_library,
        profile_store,
        execute: Callable[[str, str | None, object], object],
    ) -> None:
        self.scene_store = scene_store
        self.look_library = look_library
        self.profile_store = profile_store
        self.execute = execute

    def dispatch(self, message: object) -> dict:
        if not isinstance(message, dict):
            return {"ok": False, "error": "Command must be an object."}
        if set(message) - {"command", "id", "value"}:
            return {"ok": False, "error": "Command contains unsupported fields."}
        command = message.get("command")
        item_id = message.get("id")
        value = message.get("value")
        if not isinstance(command, str) or command not in _COMMANDS:
            return {"ok": False, "error": "Unknown command."}
        if command in {"scene", "look", "profile", "toggle"}:
            if not isinstance(item_id, str) or not item_id:
                return {"ok": False, "error": f"{command} requires an id."}
        elif item_id is not None:
            return {"ok": False, "error": f"{command} does not accept an id."}
        if command == "scene" and self.scene_store.get(item_id) is None:
            return {"ok": False, "error": "Unknown scene."}
        if command == "look" and item_id not in {
            look.id for look in self.look_library.list()
        }:
            return {"ok": False, "error": "Unknown look."}
        if command == "profile" and self.profile_store.get(item_id) is None:
            return {"ok": False, "error": "Unknown Island profile."}
        if command == "toggle":
            if item_id not in _TOGGLES or not isinstance(value, bool):
                return {"ok": False, "error": "Unknown or invalid toggle."}
        elif value is not None:
            return {"ok": False, "error": f"{command} does not accept a value."}
        try:
            result = self.execute(command, item_id, value)
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            return {"ok": False, "error": str(exc)}
        if isinstance(result, dict):
            return result
        if result is False:
            return {"ok": False, "error": f"{command} failed."}
        return {"ok": True, "result": result}
