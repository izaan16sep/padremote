from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget


class MiniIslandStage(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setFixedHeight(52)
        self.setAccessibleName("Float style live preview")
        self.theme_manager.theme_changed.connect(self.update)

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        first, second = theme.thumb.backdrop
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(first))
        gradient.setColorAt(1, QColor(second))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), gradient)
        screen = self.rect().adjusted(2, 2, -2, -2)
        painter.setPen(QPen(QColor(theme.colors["line"]), 1))
        painter.setBrush(QColor(theme.colors["surface"]))
        painter.drawRoundedRect(screen, 6, 6)
        island_width = min(74, max(34, self.width() // 3))
        island = self.rect().adjusted(
            (self.width() - island_width) // 2,
            15,
            -(self.width() - island_width) // 2,
            -24,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.colors["island"]))
        painter.drawRoundedRect(island, 8, 8)
        painter.setPen(QPen(QColor(theme.colors["accent"]), 2))
        painter.drawLine(
            island.left() + 8,
            island.center().y(),
            island.left() + min(26, island.width() - 8),
            island.center().y(),
        )
