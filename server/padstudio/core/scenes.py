from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .triggers import Trigger, TriggerEngine

log = logging.getLogger(__name__)

SCENE_MAX_BYTES = 64 * 1024
SCENE_MAX_FILES = 50
SCENE_MAX_STEPS = 64
SCENE_MAX_TRIGGERS = 32
_SCENE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
_ICON_ID = re.compile(r"[a-z][a-z0-9-]{0,47}\Z")
_PROCESS_NAME = re.compile(r"[^\\/:\x00-\x1f]{1,260}\Z")
SCENE_ACTIONS = frozenset({
    "theme", "desktop_icons", "wallpaper_pause", "wallpaper", "taskbar",
    "island_profile", "look", "tool", "performance", "island",
})
TRIGGER_KINDS = frozenset({"time", "process", "phone", "power", "idle"})


@dataclass(frozen=True)
class SceneStep:
    action: str
    value: object = None


@dataclass(frozen=True)
class Scene:
    id: str
    name: str
    steps: tuple[SceneStep, ...]
    icon: str = "clapperboard"
    summary: str = ""
    triggers: tuple[Trigger, ...] = ()
    on_error: str = "rollback"


BUILTIN_SCENES = (
    Scene(
        "work", "Work", (SceneStep("theme", "light"),),
        summary="Switch Windows to light mode.",
    ),
    Scene(
        "night", "Night", (SceneStep("theme", "dark"),),
        summary="Switch Windows to dark mode.",
    ),
    Scene(
        "game", "Game", (SceneStep("wallpaper_pause", "true"),),
        summary="Pause the live wallpaper.",
    ),
    Scene(
        "presentation", "Presentation",
        (SceneStep("desktop_icons", "false"),),
        summary="Hide desktop icons.",
    ),
    Scene(
        "clean", "Clean", (SceneStep("desktop_icons", "true"),),
        summary="Show desktop icons.",
    ),
)


class SceneStore:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def list(self) -> list[Scene]:
        scenes = list(BUILTIN_SCENES)
        if not self.directory.is_dir():
            return scenes
        paths = sorted(self.directory.glob("*.json"))
        if len(paths) > SCENE_MAX_FILES:
            log.warning(
                "Ignoring scene files beyond the custom scene limit of %s.",
                SCENE_MAX_FILES,
            )
        for path in paths[:SCENE_MAX_FILES]:
            try:
                scene = self._read(path)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                log.warning("Skipping invalid scene file %s: %s", path.name, exc)
                continue
            if scene.id in {item.id for item in BUILTIN_SCENES}:
                log.warning("Skipping scene file with built-in id %s.", path.name)
                continue
            scenes.append(scene)
        return scenes

    def get(self, scene_id: str) -> Scene | None:
        if not isinstance(scene_id, str):
            return None
        for scene in self.list():
            if scene.id == scene_id:
                return scene
        return None

    def save(self, scene: Scene) -> Scene:
        validated = validate_scene(scene)
        if validated.id in {item.id for item in BUILTIN_SCENES}:
            raise ValueError("Built-in scenes cannot be overwritten.")
        if not (self.directory / f"{validated.id}.json").exists():
            custom = [
                path for path in self.directory.glob("*.json")
                if path.stem not in {item.id for item in BUILTIN_SCENES}
            ] if self.directory.exists() else []
            if len(custom) >= SCENE_MAX_FILES:
                raise ValueError("The custom scene limit is 50.")
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{validated.id}.json"
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        temporary.write_text(
            json.dumps(scene_to_data(validated), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if temporary.stat().st_size > SCENE_MAX_BYTES:
            temporary.unlink(missing_ok=True)
            raise ValueError("The scene file is larger than 64 KB.")
        temporary.replace(target)
        return validated

    def delete(self, scene_id: str) -> bool:
        if not isinstance(scene_id, str) or not _SCENE_ID.fullmatch(scene_id):
            return False
        if scene_id in {item.id for item in BUILTIN_SCENES}:
            return False
        path = self.directory / f"{scene_id}.json"
        if not path.is_file():
            return False
        path.unlink()
        return True

    def _read(self, path: Path) -> Scene:
        raw = path.read_bytes()
        if len(raw) > SCENE_MAX_BYTES:
            raise ValueError("The scene file is larger than 64 KB.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("The scene file is not valid UTF-8 JSON.") from exc
        scene = validate_scene(data)
        if path.stem != scene.id:
            raise ValueError("The scene filename must match its id.")
        return scene


def validate_scene(value: Scene | object) -> Scene:
    if isinstance(value, Scene):
        data = scene_to_data(value)
    elif isinstance(value, dict):
        data = value
    else:
        raise ValueError("A scene must be a JSON object.")
    if data.get("schema", 1) != 1:
        raise ValueError("Unsupported scene schema.")
    if set(data) - {
        "schema", "id", "name", "icon", "summary", "steps", "triggers",
        "on_error",
    }:
        raise ValueError("Scene contains unsupported fields.")
    scene_id = data.get("id")
    name = data.get("name")
    icon = data.get("icon", "clapperboard")
    summary = data.get("summary", "")
    on_error = data.get("on_error", "rollback")
    steps = data.get("steps")
    triggers = data.get("triggers", [])
    if not isinstance(scene_id, str) or not _SCENE_ID.fullmatch(scene_id):
        raise ValueError("Scene id must be a lowercase identifier.")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ValueError("Scene name must contain 1 to 80 characters.")
    if not isinstance(icon, str) or not _ICON_ID.fullmatch(icon):
        raise ValueError("Scene icon must be a Lucide icon id.")
    if not isinstance(summary, str) or len(summary) > 160:
        raise ValueError("Scene summary must be at most 160 characters.")
    if not isinstance(on_error, str) or on_error not in {"continue", "rollback"}:
        raise ValueError("Scene on_error must be continue or rollback.")
    if not isinstance(steps, (list, tuple)) or not 1 <= len(steps) <= SCENE_MAX_STEPS:
        raise ValueError("A scene must contain 1 to 64 steps.")
    clean_steps = tuple(_validate_step(item) for item in steps)
    if not isinstance(triggers, (list, tuple)) or len(triggers) > SCENE_MAX_TRIGGERS:
        raise ValueError("A scene can have at most 32 triggers.")
    clean_triggers = tuple(_validate_trigger(item, scene_id) for item in triggers)
    if len({trigger.id for trigger in clean_triggers}) != len(clean_triggers):
        raise ValueError("Scene trigger ids must be unique.")
    return Scene(
        scene_id, name.strip(), clean_steps, icon, summary.strip(),
        clean_triggers, on_error,
    )


def _validate_step(value: object) -> SceneStep:
    if isinstance(value, SceneStep):
        action, step_value = value.action, value.value
    elif isinstance(value, dict):
        action, step_value = value.get("action"), value.get("value")
    else:
        raise ValueError("Scene steps must be objects.")
    if not isinstance(action, str) or action not in SCENE_ACTIONS:
        raise ValueError("Unknown scene step action.")
    if action == "tool":
        if (
            not isinstance(step_value, dict)
            or not isinstance(step_value.get("id"), str)
            or not _SCENE_ID.fullmatch(step_value["id"])
            or not isinstance(step_value.get("action"), str)
            or step_value.get("action") not in {"start", "stop"}
        ):
            raise ValueError("Tool steps need a valid id and start/stop action.")
        step_value = {
            "id": step_value["id"],
            "action": step_value["action"],
        }
    elif action == "theme":
        if not isinstance(step_value, str) or step_value not in {"light", "dark"}:
            raise ValueError("Windows theme steps must be light or dark.")
    elif action == "desktop_icons":
        if not isinstance(step_value, (str, bool)) or step_value not in {"true", "false", True, False}:
            raise ValueError("Desktop icon steps must be true or false.")
        step_value = str(step_value).lower()
    elif action == "wallpaper_pause":
        if step_value is not None and (
            not isinstance(step_value, str) or step_value not in {"true", "false"}
        ):
            raise ValueError("Wallpaper pause steps must be true or false.")
    elif action in {"look", "island_profile", "wallpaper"}:
        if not isinstance(step_value, str) or not _SCENE_ID.fullmatch(step_value):
            raise ValueError(f"{action} steps need a valid id.")
    elif action == "taskbar":
        if not isinstance(step_value, (str, bool)) or step_value not in {"true", "false", True, False}:
            raise ValueError("Taskbar steps must be true or false.")
        step_value = str(step_value).lower()
    elif action == "performance":
        if not isinstance(step_value, (str, bool)) or step_value not in {"true", "false", True, False}:
            raise ValueError("Performance steps must be true or false.")
        step_value = str(step_value).lower()
    elif action == "island":
        if (
            not isinstance(step_value, (str, bool))
            or step_value not in {"show", "hide", "true", "false", True, False}
        ):
            raise ValueError("Island steps must show or hide the Island.")
        step_value = str(step_value).lower()
    return SceneStep(action, step_value)


def _validate_trigger(value: object, scene_id: str) -> Trigger:
    if isinstance(value, Trigger):
        kind, trigger_value, trigger_id = value.kind, value.value, value.id
    elif isinstance(value, dict):
        kind = value.get("kind")
        trigger_value = value.get("value")
        trigger_id = value.get("id")
    else:
        raise ValueError("Scene triggers must be objects.")
    if (
        not isinstance(kind, str)
        or kind not in TRIGGER_KINDS
        or not isinstance(trigger_value, str)
        or not trigger_value
    ):
        raise ValueError("Unknown or invalid scene trigger.")
    if not trigger_id:
        trigger_id = f"{scene_id}:{kind}:{trigger_value}"
    if not isinstance(trigger_id, str) or len(trigger_id) > 300:
        raise ValueError("Scene trigger id is invalid.")
    if kind == "time":
        from datetime import datetime
        try:
            datetime.strptime(trigger_value, "%H:%M")
        except ValueError as exc:
            raise ValueError("Time triggers must use HH:MM.") from exc
    elif kind == "process" and not _PROCESS_NAME.fullmatch(trigger_value):
        raise ValueError("Process triggers need an executable name.")
    elif kind == "phone" and trigger_value not in {"connected", "disconnected"}:
        raise ValueError("Phone triggers must be connected or disconnected.")
    elif kind == "power" and trigger_value not in {"ac", "battery"}:
        raise ValueError("Power triggers must be ac or battery.")
    elif kind == "idle":
        try:
            seconds = int(trigger_value)
        except ValueError as exc:
            raise ValueError("Idle triggers need a whole number of seconds.") from exc
        if not 1 <= seconds <= 3600:
            raise ValueError("Idle trigger seconds must be from 1 to 3600.")
        trigger_value = str(seconds)
    return Trigger(trigger_id, kind, trigger_value, scene_id)


def scene_to_data(scene: Scene) -> dict:
    return {
        "schema": 1,
        "id": scene.id,
        "name": scene.name,
        "icon": scene.icon,
        "summary": scene.summary,
        "steps": [
            {"action": step.action, "value": step.value}
            for step in scene.steps
        ],
        "triggers": [
            {"id": trigger.id, "kind": trigger.kind, "value": trigger.value}
            for trigger in scene.triggers
        ],
        "on_error": scene.on_error,
    }


class SceneExecutor:
    def __init__(self, handlers: dict[str, Callable[[object], bool]],
                 timeout_s: float = 10.0) -> None:
        self.handlers = handlers
        self.timeout_s = timeout_s
        self.applied: list[SceneStep] = []
        self.last_error: str | None = None
        self.rollback_errors: list[str] = []

    def apply(self, scene: Scene) -> bool:
        self.applied = []
        self.last_error = None
        self.rollback_errors = []
        succeeded = True
        for step in scene.steps:
            handler = self.handlers.get(step.action)
            if handler is None:
                self.last_error = f"No handler for scene action: {step.action}"
                succeeded = False
                if scene.on_error == "rollback":
                    self.rollback()
                    return False
                continue
            self.applied.append(step)
            try:
                step_succeeded = handler(step.value)
            except Exception as exc:
                step_succeeded = False
                self.last_error = f"{step.action} failed: {exc}"
            if not step_succeeded:
                succeeded = False
                if self.last_error is None:
                    self.last_error = f"{step.action} failed"
                if scene.on_error == "rollback":
                    self.rollback()
                    return False
        return succeeded

    def rollback(self) -> bool:
        self.rollback_errors = []
        for step in reversed(self.applied):
            handler = self.handlers.get(step.action)
            if handler is None:
                self.rollback_errors.append(f"No handler for scene action: {step.action}")
                continue
            try:
                if not handler(None):
                    self.rollback_errors.append(f"Could not roll back {step.action}")
            except Exception as exc:
                self.rollback_errors.append(f"Could not roll back {step.action}: {exc}")
        self.applied.clear()
        return not self.rollback_errors
