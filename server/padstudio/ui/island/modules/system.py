from __future__ import annotations

import math

from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

from ...metrics import ISLAND_SYSTEM_BAR_HEIGHT
from ...services.models import Snapshot
from ...strings import text


class SystemModule(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.bars: dict[str, QProgressBar] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for key in ("cpu", "ram", "gpu"):
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setMinimumHeight(ISLAND_SYSTEM_BAR_HEIGHT)
            bar.setAccessibleName(text(f"system_{key}"))
            bar.setAccessibleDescription(text("system_stat_description"))
            bar.setFormat(text("not_available"))
            self.bars[key] = bar
            layout.addWidget(bar)

    def glance(self, snapshot: Snapshot) -> tuple[str, int, str]:
        value = self._percentage(snapshot.system.cpu)
        label = (
            text("system_cpu_glance").format(value=round(value))
            if value is not None
            else text("system_cpu_unavailable")
        )
        return label, 10, text("island_system_icon")

    def update_snapshot(self, snapshot: Snapshot) -> None:
        for key in ("cpu", "ram", "gpu"):
            value = self._percentage(getattr(snapshot.system, key))
            bar = self.bars[key]
            if value is None:
                bar.setValue(0)
                bar.setFormat(text("not_available"))
            else:
                bar.setValue(round(value))
                bar.setFormat(text("system_bar_format").format(value=round(value)))

    @staticmethod
    def peek_request(_previous: Snapshot, _current: Snapshot) -> None:
        return None

    @staticmethod
    def _percentage(value: object) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not math.isfinite(value):
            return None
        return max(0.0, min(100.0, float(value)))
