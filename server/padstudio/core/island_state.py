from __future__ import annotations


class PointerActivity:
    def __init__(self, active_window_s: float = 2.0) -> None:
        self.active_window_s = active_window_s
        self._moves: int | None = None
        self._last_activity = 0.0

    def observe(self, moves: int, now: float) -> None:
        if isinstance(moves, bool) or not isinstance(moves, int):
            return
        if self._moves is None or moves != self._moves:
            self._moves = moves
            self._last_activity = now

    def is_active(self, now: float) -> bool:
        return now - self._last_activity < self.active_window_s


class PeekController:
    def __init__(self, duration_s: float = 3.0) -> None:
        self.duration_s = duration_s
        self._until = 0.0

    def start(self, now: float, pad_active: bool) -> bool:
        if pad_active:
            return False
        self._until = now + self.duration_s
        return True

    def active(self, now: float, pad_active: bool = False) -> bool:
        if pad_active:
            self._until = 0.0
            return False
        return now < self._until
