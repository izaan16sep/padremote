from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class SceneStep:
    action: str
    value: str | None = None


@dataclass(frozen=True)
class Scene:
    id: str
    name: str
    steps: tuple[SceneStep, ...]


BUILTIN_SCENES = (
    Scene("work", "Work", (SceneStep("theme", "light"),)),
    Scene("night", "Night", (SceneStep("theme", "dark"),)),
    Scene("game", "Game", (SceneStep("wallpaper_pause", "true"),)),
    Scene("presentation", "Presentation", (SceneStep("desktop_icons", "false"),)),
    Scene("clean", "Clean", (SceneStep("desktop_icons", "true"),)),
)


class SceneExecutor:
    def __init__(self, handlers: dict[str, Callable[[str | None], bool]],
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
        for step in scene.steps:
            handler = self.handlers.get(step.action)
            if handler is None:
                self.last_error = f"No handler for scene action: {step.action}"
                self.rollback()
                return False
            self.applied.append(step)
            try:
                succeeded = handler(step.value)
            except Exception as exc:
                self.last_error = f"{step.action} failed: {exc}"
                self.rollback()
                return False
            if not succeeded:
                self.last_error = f"{step.action} failed"
                self.rollback()
                return False
        return True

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
