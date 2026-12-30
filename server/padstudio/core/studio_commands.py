from __future__ import annotations

from typing import Callable


_COMMANDS = frozenset({
    "scene", "toggle", "look", "profile", "state", "raise", "quit", "volume",
})
_TOGGLES = frozenset({
    "dark_mode", "desktop_icons", "taskbar_autohide", "wallpaper_paused",
    "mute", "island_visible",
    # M39 names kept for compatibility with already-shipped callers.
    "island", "taskbar_hide", "wallpaper_pause",
})
_VOLUME_STEPS = frozenset({-5, 5})


def _failure(message: str) -> dict:
    return {"ok": False, "error": message, "msg": message}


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
            return _failure("Command must be an object.")
        if "c" in message:
            parsed = self._parse_k10(message)
        else:
            parsed = self._parse_legacy(message)
        if isinstance(parsed, dict):
            return parsed
        command, item_id, value = parsed
        if command in {"scene", "look", "profile", "toggle"}:
            if not isinstance(item_id, str) or not item_id:
                return _failure(f"{command} requires an id.")
        if command == "scene" and self.scene_store.get(item_id) is None:
            return _failure("Unknown scene.")
        if command == "look" and item_id not in {
            look.id for look in self.look_library.list()
        }:
            return _failure("Unknown look.")
        if command == "profile" and self.profile_store.get(item_id) is None:
            return _failure("Unknown Island profile.")
        if command == "toggle" and item_id not in _TOGGLES:
            return _failure("Unknown toggle.")
        if command == "volume" and (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value not in _VOLUME_STEPS
        ):
            return _failure("Volume step must be -5 or 5.")
        try:
            result = self.execute(command, item_id, value)
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            return _failure(str(exc))
        if isinstance(result, dict):
            response = dict(result)
        else:
            response = {"ok": result is not False, "result": result}
        response.setdefault("ok", True)
        if response["ok"] is not True:
            text = str(
                response.get("msg")
                or response.get("error")
                or response.get("message")
                or f"{command} failed."
            )
            response["msg"] = text
            response.setdefault("error", text)
        else:
            response["ok"] = True
            response.setdefault(
                "msg",
                str(response.get("message") or ""),
            )
        return response

    @staticmethod
    def _parse_legacy(message: dict):
        if set(message) - {"command", "id", "value"}:
            return _failure("Command contains unsupported fields.")
        command = message.get("command")
        item_id = message.get("id")
        value = message.get("value")
        if not isinstance(command, str) or command not in _COMMANDS - {"volume"}:
            return _failure("Unknown command.")
        if command in {"scene", "look", "profile", "toggle"}:
            if not isinstance(item_id, str) or not item_id:
                return _failure(f"{command} requires an id.")
        elif item_id is not None:
            return _failure(f"{command} does not accept an id.")
        if command == "toggle":
            if not isinstance(value, bool):
                return _failure("Unknown or invalid toggle.")
        elif value is not None:
            return _failure(f"{command} does not accept a value.")
        return command, item_id, value

    @staticmethod
    def _parse_k10(message: dict):
        if set(message) - {"c", "id", "v", "step", "page"}:
            return _failure("Command contains unsupported fields.")
        command = message.get("c")
        if not isinstance(command, str) or command not in _COMMANDS:
            return _failure("Unknown command.")
        item_id = message.get("id")
        has_value = "v" in message
        has_step = "step" in message
        has_page = "page" in message
        if command in {"scene", "look", "profile"}:
            if has_value or has_step or has_page:
                return _failure(f"{command} contains unsupported fields.")
            if not isinstance(item_id, str) or not item_id:
                return _failure(f"{command} requires an id.")
            return command, item_id, None
        if command == "toggle":
            if has_step or has_page:
                return _failure("toggle contains unsupported fields.")
            if not isinstance(item_id, str) or not item_id:
                return _failure("toggle requires an id.")
            value = message.get("v")
            if not has_value or not isinstance(value, (bool, int)):
                return _failure("Unknown or invalid toggle.")
            if value not in (0, 1, True, False):
                return _failure("Unknown or invalid toggle.")
            return command, item_id, bool(value)
        if command == "volume":
            if (
                item_id is not None or has_value or has_page
                or not has_step
            ):
                return _failure("volume accepts only a step.")
            step = message.get("step")
            if (
                isinstance(step, bool)
                or not isinstance(step, int)
                or step not in _VOLUME_STEPS
            ):
                return _failure("Volume step must be -5 or 5.")
            return command, None, step
        if command == "raise":
            if item_id is not None or has_value or has_step:
                return _failure("raise contains unsupported fields.")
            page = message.get("page") if has_page else None
            if page is not None and (not isinstance(page, str) or not page):
                return _failure("raise page must be a page id.")
            return command, page, None
        if item_id is not None or has_value or has_step or has_page:
            return _failure(f"{command} contains unsupported fields.")
        return command, None, None
