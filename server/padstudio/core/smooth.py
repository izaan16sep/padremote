from __future__ import annotations


class SmoothGuard:
    def __init__(self, enabled: bool = False, threshold_ms: float = 8.0) -> None:
        self.enabled = enabled
        self.threshold_ms = threshold_ms

    def readout(self, jitter_p99_ms: float) -> str:
        if jitter_p99_ms <= 0:
            return "Jitter: no packets"
        state = "guard active" if (
            self.enabled and jitter_p99_ms > self.threshold_ms
        ) else "guard idle"
        return f"Jitter p99 {jitter_p99_ms:.1f} ms | {state}"
