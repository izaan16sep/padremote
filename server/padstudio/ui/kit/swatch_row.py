from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget
from PySide6.QtGui import QColor

from ..metrics import SWATCH_SIZE


class SwatchRow(QWidget):
    def __init__(self, colors: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Accent swatches")
        self.setMinimumHeight(SWATCH_SIZE + 20)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.buttons = []
        for color in colors:
            swatch = QPushButton()
            swatch.setAccessibleName(f"Accent {color}")
            swatch.setMinimumSize(SWATCH_SIZE, SWATCH_SIZE)
            palette = swatch.palette()
            palette.setColor(palette.ColorRole.Button, QColor(color))
            swatch.setPalette(palette)
            layout.addWidget(swatch)
            self.buttons.append(swatch)
