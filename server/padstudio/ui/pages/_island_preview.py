from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..island.paint import paint_island_shell, shell_rect
from ..island.styles import style_for
from ..metrics import ISLAND_STAGE_GRADIENT_END, ISLAND_STAGE_GRADIENT_START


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
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(ISLAND_STAGE_GRADIENT_START))
        gradient.setColorAt(1, QColor(ISLAND_STAGE_GRADIENT_END))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), gradient)

        spec = self.spec
        width = min(126.0, max(64.0, self.width() * 0.82))
        height = 26.0
        left = self.rect().center().x() - width / 2
        top = self.rect().center().y() - height / 2
        title_font = QFont()
        title_font.setPointSizeF(6.5)
        title_font.setWeight(QFont.Weight.DemiBold)
        time_font = QFont(title_font)
        time_font.setPointSizeF(5.5)
        painter.setFont(title_font)
        painter.setPen(QColor(colors["on_island"]))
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
            painter.setPen(QColor(colors["on_island"]))
            painter.setFont(time_font)
            painter.drawText(
                left_rect.adjusted(4, 0, -2, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "9:41",
            )
            painter.setFont(title_font)
            painter.drawText(
                right_rect.adjusted(4, 0, -2, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "Golden",
            )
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
            painter.setPen(QColor(colors["on_island"]))
            painter.setFont(title_font)
            painter.drawText(
                rect.adjusted(34, 0, -30, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "Golden Hour",
            )
            painter.setFont(time_font)
            painter.drawText(
                rect.adjusted(0, 0, -4, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                "9:41",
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
        painter.setPen(QColor(colors["on_island"]))
        painter.setFont(title_font)
        painter.drawText(
            rect.adjusted(8, 0, -30, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "Golden Hour",
        )
        painter.setFont(time_font)
        painter.drawText(
            rect.adjusted(0, 0, -6, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            "9:41",
        )
