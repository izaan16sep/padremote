from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..island.paint import paint_island_shell, shell_rect
from ..island.styles import style_for


class MiniIslandStage(QWidget):
    """Small live stage on each Style tile; paints the tile's own style."""

    def __init__(self, theme_manager, style_id: str = "float", parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.spec = style_for(style_id)
        self.setFixedHeight(52)
        self.setAccessibleName(f"{self.spec.id} style live preview")
        self.theme_manager.theme_changed.connect(self.update)

    def set_style(self, style_id: object) -> None:
        self.spec = style_for(style_id)
        self.setAccessibleName(f"{self.spec.id} style live preview")
        self.update()

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        first, second = theme.thumb.backdrop
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(first))
        gradient.setColorAt(1, QColor(second))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), gradient)
        screen = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(QPen(QColor(colors["line"]), 1))
        painter.setBrush(QColor(colors["surface"]))
        painter.drawRoundedRect(screen, 6, 6)

        spec = self.spec
        width = min(84.0, max(46.0, screen.width() * 0.5))
        height = 24.0
        left = screen.center().x() - width / 2
        top = screen.top() + 5.0 if not spec.joined_edge else screen.top() + 4.0
        rect = QRectF(left, top, width, height)
        if spec.resting == "pods":
            gap = 4.0
            pod_w = (width - gap) / 2
            left_rect = QRectF(left, top, pod_w, height)
            right_rect = QRectF(left + pod_w + gap, top, pod_w, height)
            for pod in (left_rect, right_rect):
                paint_island_shell(
                    painter, shell_rect(pod, spec), theme, spec,
                    min(height / 2, width / 2), opacity=1.0,
                )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["accent"]))
            painter.drawRoundedRect(
                QRectF(left + 7, top + height / 2 - 1.5, 14, 3), 1.5, 1.5,
            )
            painter.setBrush(QColor(colors["on_island"]))
            painter.setOpacity(0.7)
            painter.drawRoundedRect(
                QRectF(
                    right_rect.left() + 7, top + height / 2 - 1.5,
                    right_rect.width() - 14, 3,
                ),
                1.5, 1.5,
            )
            painter.setOpacity(1.0)
            return

        if spec.shape == "bare":
            line = QColor(colors.get("glow", colors["accent"]))
            line.setAlpha(230)
            painter.setPen(QPen(line, 2))
            painter.drawLine(
                round(left + 4), round(top + height),
                round(left + width - 4), round(top + height),
            )
            painter.setPen(QPen(QColor(colors["on_island"]), 2))
            painter.drawLine(
                round(left + 8), round(top + height / 2),
                round(left + min(width - 8, 28)), round(top + height / 2),
            )
            return

        radius = min(
            height / 2 if spec.resting == "pill" else float(spec.radius_scale),
            height / 2,
            width / 2,
        )
        paint_island_shell(
            painter, shell_rect(rect, spec), theme, spec, radius,
            opacity=1.0,
        )
        # A tiny content hint per style: line, blocks, or accent pill.
        inner = QRectF(left + 8, top + height / 2 - 2, width - 16, 4)
        accent = QColor(colors.get("glow", colors["accent"]))
        if spec.bar == "blocks":
            painter.setPen(QColor(colors["on_island"]))
            painter.drawText(
                inner, Qt.AlignmentFlag.AlignCenter,
                "####----",
            )
        elif spec.bar == "segments":
            painter.setPen(Qt.PenStyle.NoPen)
            count = 6
            gap = 1.0
            seg_w = (inner.width() - gap * (count - 1)) / count
            for index in range(count):
                color = QColor(accent if index < 3 else colors["on_island"])
                if index >= 3:
                    color.setAlpha(70)
                painter.setBrush(color)
                painter.drawRoundedRect(
                    QRectF(
                        inner.left() + index * (seg_w + gap),
                        inner.top(), seg_w, inner.height(),
                    ),
                    1, 1,
                )
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(
                QRectF(inner.left(), inner.top(), inner.width() * 0.6, inner.height()),
                1.5, 1.5,
            )
