from __future__ import annotations


class BackgroundExitMonitor:
    def __init__(self, timeout_s: float = 60.0) -> None:
        if timeout_s <= 0:
            raise ValueError("background exit timeout must be positive")
        self.timeout_s = timeout_s
        self.unreachable_since: float | None = None

    def update(self, reachable: bool, now: float) -> bool:
        if reachable:
            self.unreachable_since = None
            return False
        if self.unreachable_since is None:
            self.unreachable_since = now
            return False
        return now - self.unreachable_since >= self.timeout_s
