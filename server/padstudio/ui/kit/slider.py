from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSlider

from ..metrics import SLIDER_WIDTH, STUDIO_HIT


class Slider(QSlider):
    def __init__(self, parent=None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setAccessibleName("Slider")
        self.setAccessibleDescription("Use arrow keys or Page keys")
        self.setMinimumHeight(STUDIO_HIT)
        self.setFixedWidth(SLIDER_WIDTH)
