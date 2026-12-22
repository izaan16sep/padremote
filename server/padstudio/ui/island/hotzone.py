from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..metrics import ISLAND_HOTZONE_THICKNESS_DP
from .placement import Rect


def hotzone_rect(
    edge: str,
    island: Rect,
    screen: Rect,
    length: int,
    *,
    scale: float = 1.0,
) -> Rect:
    thickness = max(1, round(ISLAND_HOTZONE_THICKNESS_DP * scale))
    length = max(thickness, round(length))
    if edge == "top":
        return Rect(
            island.x + (island.width - length) // 2,
            screen.y,
            length,
            thickness,
        )
    if edge == "bottom":
        return Rect(
            island.x + (island.width - length) // 2,
            screen.bottom - thickness,
            length,
            thickness,
        )
    if edge == "left":
        return Rect(
            screen.x,
            island.y + (island.height - length) // 2,
            thickness,
            length,
        )
    if edge == "right":
        return Rect(
            screen.right - thickness,
            island.y + (island.height - length) // 2,
            thickness,
            length,
        )
    raise ValueError("edge must be top, right, bottom or left")


class HotZone(QWidget):
    entered = Signal()
    left = Signal()

    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

    def set_rect(self, rect: Rect) -> None:
        self.setGeometry(rect.x, rect.y, rect.width, rect.height)

    def enterEvent(self, event) -> None:
        self.entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.left.emit()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        del event
        color = QColor(self.theme_manager.color("island"))
        color.setAlpha(1)
        painter = QPainter(self)
        painter.fillRect(self.rect(), color)
