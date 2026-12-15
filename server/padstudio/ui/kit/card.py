from PySide6.QtWidgets import QFrame

from ..metrics import STUDIO_HIT


class Card(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Card")
        self.setMinimumHeight(STUDIO_HIT)
