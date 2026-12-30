from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .guard import SettingsJournal


@dataclass(frozen=True)
class SettingHandler:
    read: Callable[[], object]
    apply: Callable[[object], bool]
    restore: Callable[[object], bool]


class GuardedSettings:
    def __init__(
        self,
        journal: SettingsJournal,
        handlers: dict[str, SettingHandler],
    ) -> None:
        self.journal = journal
        self.handlers = handlers

    def read(self, key: str) -> object:
        return self._handler(key).read()

    def apply(self, key: str, value: object) -> bool:
        handler = self._handler(key)
        original = handler.read()
        self.journal.backup(key, original)
        if handler.apply(value):
            return True
        self.journal.restore(key, handler.restore)
        return False

    def restore(self, key: str) -> bool:
        handler = self._handler(key)
        return self.journal.restore(key, handler.restore)

    def restore_all(self) -> None:
        self.journal.recover(self._restore_recovered)

    def _restore_recovered(self, key: str, value: object) -> bool:
        return self._handler(key).restore(value)

    def _handler(self, key: str) -> SettingHandler:
        try:
            return self.handlers[key]
        except KeyError as exc:
            raise KeyError(f"Unknown guarded setting: {key}") from exc
