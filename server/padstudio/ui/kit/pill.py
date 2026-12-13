from PySide6.QtWidgets import QLabel

from ..metrics import PILL_HEIGHT, STUDIO_HIT


class Pill(QLabel):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setAccessibleName(text)
        self.setMinimumHeight(PILL_HEIGHT)
        self.setMinimumWidth(STUDIO_HIT)
