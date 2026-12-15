from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..metrics import (
    ISLAND_BORDER_ALPHA,
    ISLAND_BORDER_WIDTH,
    ISLAND_GLASS_MIN_OPACITY,
    ISLAND_PERCENT_SCALE,
)


class IslandSurface(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self._corner_radius = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.theme_manager.theme_changed.connect(self.update)

    @property
    def corner_radius(self) -> float:
        return (
            self.theme_manager.theme.shape.island
            if self._corner_radius is None
            else self._corner_radius
        )

    def set_corner_radius(self, radius: float) -> None:
        self._corner_radius = max(0.0, radius)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        rect = QRectF(self.rect())
        radius = self.corner_radius
        opacity = (
            max(ISLAND_GLASS_MIN_OPACITY, min(1.0, theme.glass_opacity))
            if theme.material == "glass"
            else 1.0
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        fill = QColor(theme.colors["island"])
        fill.setAlpha(round(255 * opacity))
        painter.fillPath(path, fill)

        border = QColor(theme.colors["on_island"])
        border.setAlpha(
            round(255 * ISLAND_BORDER_ALPHA / ISLAND_PERCENT_SCALE)
        )
        border_rect = rect.adjusted(
            ISLAND_BORDER_WIDTH / 2,
            ISLAND_BORDER_WIDTH / 2,
            -ISLAND_BORDER_WIDTH / 2,
            -ISLAND_BORDER_WIDTH / 2,
        )
        painter.setPen(QPen(border, ISLAND_BORDER_WIDTH))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            border_rect,
            max(0, radius - ISLAND_BORDER_WIDTH / 2),
            max(0, radius - ISLAND_BORDER_WIDTH / 2),
        )
        painter.end()
