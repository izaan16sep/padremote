from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Trigger:
    id: str
    kind: str
    value: str
    scene_id: str


class TriggerEngine:
    def __init__(self, poll_s: float = 2.0) -> None:
        self.poll_s = poll_s
        self.triggers: list[Trigger] = []

    def add(self, trigger: Trigger) -> None:
        if trigger.kind not in {"time", "process", "phone", "power", "idle"}:
            raise ValueError("unknown trigger kind")
        self.triggers = [item for item in self.triggers if item.id != trigger.id]
        self.triggers.append(trigger)

    def replace(self, triggers) -> None:
        clean: list[Trigger] = []
        seen: set[str] = set()
        for trigger in triggers:
            if not isinstance(trigger, Trigger):
                raise ValueError("triggers must contain Trigger values")
            if trigger.kind not in {"time", "process", "phone", "power", "idle"}:
                raise ValueError("unknown trigger kind")
            if not trigger.id or not trigger.scene_id or trigger.id in seen:
                raise ValueError("trigger ids and scene ids must be unique and nonempty")
            clean.append(trigger)
            seen.add(trigger.id)
        self.triggers = clean

    def matching(self, kind: str, value: str) -> list[Trigger]:
        return [item for item in self.triggers
                if item.kind == kind and item.value == value]
