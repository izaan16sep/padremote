from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from ..metrics import COLLAPSIBLE_HEADER_HEIGHT, SPACING


class _CollapsibleHeader(QPushButton):
    """Checkable header button with a token-coloured chevron on the right."""

    def __init__(self, title: str, theme_manager=None, parent=None) -> None:
        super().__init__(title, parent)
        self.theme_manager = theme_manager
        self.setCheckable(True)
        self.setMinimumHeight(COLLAPSIBLE_HEADER_HEIGHT)
        self.setAccessibleName(title)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(lambda _theme: self.update())

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        colors = (
            self.theme_manager.theme.colors
            if self.theme_manager is not None else None
        )
        color = (
            QColor(colors["accent"] if self.isChecked() else colors["muted"])
            if colors is not None
            else self.palette().color(self.palette().ColorRole.ButtonText)
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center_y = self.height() / 2
        right = self.width() - SPACING[3]
        size = 5
        if self.isChecked():
            points = [
                QPointF(right - size, center_y - size / 2),
                QPointF(right + size, center_y - size / 2),
                QPointF(right, center_y + size),
            ]
        else:
            points = [
                QPointF(right - size / 2, center_y - size),
                QPointF(right + size, center_y),
                QPointF(right - size / 2, center_y + size),
            ]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPolygon(QPolygonF(points))
        painter.end()


class Collapsible(QWidget):
    """Expand/collapse container controlled by an accessible checkable header."""

    toggled = Signal(bool)

    def __init__(
        self, title: str, parent=None, *, expanded: bool = False, theme_manager=None,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setAccessibleName(title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING[1])
        self.header = _CollapsibleHeader(title, theme_manager, self)
        self.header.setAccessibleDescription(title)
        self.content = QWidget(self)
        self.content.setProperty("role", "background")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(SPACING[2])
        self.header.toggled.connect(self._on_toggled)
        layout.addWidget(self.header)
        layout.addWidget(self.content)
        self.set_expanded(expanded)

    def _on_toggled(self, expanded: bool) -> None:
        self.content.setVisible(expanded)
        self.toggled.emit(expanded)

    def set_expanded(self, expanded: bool) -> None:
        self.header.setChecked(bool(expanded))
        self.content.setVisible(bool(expanded))
        self.updateGeometry()

    def is_expanded(self) -> bool:
        return self.header.isChecked()

    def add_widget(self, widget: QWidget) -> QWidget:
        self.content_layout.addWidget(widget)
        return widget

    def addWidget(self, widget: QWidget) -> QWidget:
        return self.add_widget(widget)
