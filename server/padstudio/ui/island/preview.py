from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ..strings import text


class IslandPreview(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setAccessibleName(text("looks_demo_track"))
        self.setAccessibleDescription(text("looks_demo_artist"))
        self.setMinimumSize(380, 96)
        self.setMaximumHeight(96)
        self.theme_manager.theme_changed.connect(self.update)

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = theme.shape.large
        painter.setPen(QColor(colors["on_island"]))
        painter.setBrush(QColor(colors["island"]))
        painter.drawRoundedRect(rect, radius, radius)

        art = QRectF(16, 14, 68, 68)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.thumb.tile))
        painter.drawRoundedRect(art, theme.shape.small, theme.shape.small)

        title_font = self.theme_manager.font("body", strong=True)
        painter.setFont(title_font)
        painter.setPen(QColor(colors["on_island"]))
        painter.drawText(
            QRectF(98, 21, max(1, self.width() - 166), 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text("looks_demo_track"),
        )
        painter.setFont(self.theme_manager.font("caption"))
        painter.setPen(QColor(colors["island_muted"]))
        painter.drawText(
            QRectF(98, 44, max(1, self.width() - 166), 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text("looks_demo_artist"),
        )

        progress = QRectF(98, 72, max(1, self.width() - 166), 4)
        painter.setBrush(QColor(colors["on_island"]))
        painter.setOpacity(0.24)
        painter.drawRoundedRect(progress, 2, 2)
        painter.setOpacity(1)
        active = QRectF(progress)
        active.setWidth(progress.width() * 0.42)
        painter.setBrush(QColor(colors["accent"]))
        painter.drawRoundedRect(active, 2, 2)

        play = QRectF(self.width() - 54, 28, 40, 40)
        painter.setBrush(QColor(colors["accent"]))
        painter.drawEllipse(play)
        triangle = QPainterPath()
        triangle.moveTo(play.x() + 16, play.y() + 11)
        triangle.lineTo(play.x() + 28, play.y() + 20)
        triangle.lineTo(play.x() + 16, play.y() + 29)
        triangle.closeSubpath()
        painter.setBrush(QColor(colors["on_accent"]))
        painter.drawPath(triangle)
