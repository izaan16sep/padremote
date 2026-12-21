from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QSizePolicy

from ..metrics import TOGGLE_HEIGHT, TOGGLE_WIDTH


class Toggle(QCheckBox):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setAccessibleName(text or "Toggle")
        self.setAccessibleDescription("On or off")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMinimumSize(TOGGLE_WIDTH, TOGGLE_HEIGHT)
        self.setMaximumHeight(TOGGLE_HEIGHT)

    def sizeHint(self) -> QSize:
        width = TOGGLE_WIDTH
        if self.text():
            width += 8 + self.fontMetrics().horizontalAdvance(self.text())
        return QSize(width, TOGGLE_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, position) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(
            0, (self.height() - TOGGLE_HEIGHT) / 2,
            TOGGLE_WIDTH, TOGGLE_HEIGHT,
        )
        palette = self.palette()
        accent = palette.color(palette.ColorRole.Highlight)
        off = palette.color(palette.ColorRole.Button)
        border = palette.color(palette.ColorRole.Mid)
        painter.setPen(QPen(accent if self.isChecked() else border, 1))
        painter.setBrush(accent if self.isChecked() else off)
        painter.drawRoundedRect(
            track.adjusted(0.5, 0.5, -0.5, -0.5),
            TOGGLE_HEIGHT / 2, TOGGLE_HEIGHT / 2,
        )
        knob_x = (
            track.right() - TOGGLE_HEIGHT + 2
            if self.isChecked() else track.left() + 2
        )
        knob = QRectF(
            knob_x, track.top() + 2,
            TOGGLE_HEIGHT - 4, TOGGLE_HEIGHT - 4,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette.color(palette.ColorRole.ButtonText))
        painter.drawEllipse(knob)
        if self.text():
            text_rect = self.rect().adjusted(TOGGLE_WIDTH + 8, 0, 0, 0)
            painter.setPen(palette.color(palette.ColorRole.WindowText))
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(accent, 2))
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(1, 1, -1, -1), 4, 4,
            )
