from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

from ..metrics import (
    COMPACT_GAP, SPACING, STATUS_CHIP_HEIGHT, STATUS_CHIP_SHAPE_SIZE,
)
from ..strings import text


_STATES = ("not_installed", "installed", "running", "error")
_SPEC = {
    "not_installed": ("status_not_installed", "muted", "ring"),
    "installed": ("status_installed", "accent", "square"),
    "running": ("status_running", "success", "triangle"),
    "error": ("status_error", "danger", "cross"),
}


def normalize_status(status: str) -> str:
    candidate = str(status or "").strip().lower().replace("-", "_").replace(" ", "_")
    if candidate in _SPEC:
        return candidate
    raise ValueError(f"unknown status chip state: {status!r}")


class _StatusShape(QWidget):
    """Painted shape badge so status is never communicated by colour alone (C22)."""

    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.shape_kind = "ring"
        self.color_role = "muted"
        self.setFixedSize(STATUS_CHIP_SHAPE_SIZE, STATUS_CHIP_SHAPE_SIZE)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(self.update)

    def paintEvent(self, event) -> None:
        del event
        colors = (
            self.theme_manager.theme.colors
            if self.theme_manager is not None else None
        )
        if colors is None:
            palette = self.palette()
            color = palette.color(palette.ColorRole.Highlight)
        else:
            color = QColor(colors[self.color_role])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        box = QRectF(
            (self.width() - side) / 2 + 1,
            (self.height() - side) / 2 + 1,
            side - 2,
            side - 2,
        )
        pen_width = max(2, round(side / 6))
        if self.shape_kind == "ring":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, pen_width))
            painter.drawEllipse(box)
        elif self.shape_kind == "square":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(box, 2, 2)
        elif self.shape_kind == "triangle":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([
                QPointF(box.left(), box.top()),
                QPointF(box.right(), box.center().y()),
                QPointF(box.left(), box.bottom()),
            ]))
        elif self.shape_kind == "cross":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(box.topLeft(), box.bottomRight())
            painter.drawLine(box.topRight(), box.bottomLeft())
        painter.end()


class StatusChip(QFrame):
    """Pill showing Not installed | Installed | Running | Error with shape and text."""

    def __init__(
        self, status: str = "not_installed", theme_manager=None, parent=None,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self._status = "not_installed"
        self.setProperty("role", "status-chip")
        self.setMinimumHeight(STATUS_CHIP_HEIGHT)
        self.setMinimumWidth(STATUS_CHIP_HEIGHT)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACING[1], SPACING[0], SPACING[1], SPACING[0])
        layout.setSpacing(COMPACT_GAP)
        self.shape_widget = _StatusShape(theme_manager, self)
        self.label = QLabel(self)
        self.label.setAccessibleName("")
        layout.addWidget(self.shape_widget)
        layout.addWidget(self.label)
        layout.addStretch(0)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(self.update)
        self.set_status(status)

    @property
    def status(self) -> str:
        return self._status

    @property
    def color_role(self) -> str:
        return _SPEC[self._status][1]

    @property
    def shape_kind(self) -> str:
        return _SPEC[self._status][2]

    def text(self) -> str:
        return self.label.text()

    def setText(self, status: str) -> None:
        self.set_status(status)

    def set_status(self, status: str) -> None:
        self._status = normalize_status(status)
        key, role, kind = _SPEC[self._status]
        label = text(key)
        self.label.setText(label)
        self.label.setAccessibleName(label)
        self.shape_widget.color_role = role
        self.shape_widget.shape_kind = kind
        self.shape_widget.update()
        self.setProperty("status", self._status)
        self.setAccessibleName(label)
        self.setAccessibleDescription(f"{text('status_chip_description')}: {label}")
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        colors = (
            self.theme_manager.theme.colors
            if self.theme_manager is not None else None
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if colors is None:
            # No theme manager (for example a bare widget in a test or
            # preview): fall back to the palette so the pill stays visible.
            palette = self.palette()
            fill = palette.color(palette.ColorRole.Window)
            border = palette.color(palette.ColorRole.Highlight)
            radius = min(8.0, self.height() / 2)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 1))
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                radius, radius,
            )
            painter.end()
            return
        theme = self.theme_manager.theme
        fill = QColor(colors["surface"])
        border = QColor(colors[self.color_role])
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1))
        radius = min(theme.shape.medium, self.height() // 2)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        painter.end()
