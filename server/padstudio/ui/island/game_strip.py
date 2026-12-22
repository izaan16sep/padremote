from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from ..metrics import ISLAND_GAME_STRIP_RADIUS, ISLAND_GAME_STRIP_SIZE
from ..services.models import Snapshot
from ..strings import text


class GameStripWindow(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.snapshot: Snapshot | None = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedSize(*ISLAND_GAME_STRIP_SIZE)
        self.setAccessibleName(text("island_game_strip"))
        self.setAccessibleDescription(text("island_game_strip_description"))
        self.theme_manager.theme_changed.connect(self.update)

    def set_snapshot(self, snapshot: Snapshot) -> None:
        self.snapshot = snapshot
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme_manager.color("island"))
        painter.drawRoundedRect(
            self.rect(), ISLAND_GAME_STRIP_RADIUS, ISLAND_GAME_STRIP_RADIUS,
        )
        painter.setPen(self.theme_manager.color("on_island"))
        values = (
            ("island_cpu", self._percent("cpu")),
            ("island_gpu", self._percent("gpu")),
            ("island_memory", self._percent("ram")),
        )
        column_width = self.width() / len(values)
        for index, (label, value) in enumerate(values):
            painter.drawText(
                round(index * column_width),
                0,
                round(column_width),
                self.height(),
                Qt.AlignmentFlag.AlignCenter,
                f"{text(label)} {value}",
            )

    def _percent(self, field: str) -> str:
        if self.snapshot is None:
            return "N/A"
        value = getattr(self.snapshot.system, field, None)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "N/A"
        return f"{round(max(0, min(100, value)))}%"
