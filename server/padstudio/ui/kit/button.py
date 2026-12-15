from PySide6.QtWidgets import QPushButton

from ..metrics import BUTTON_HEIGHT, STUDIO_HIT


class Button(QPushButton):
    def __init__(self, text: str, role: str = "secondary", parent=None) -> None:
        super().__init__(text, parent)
        self.role = role
        self.setAccessibleName(text)
        self.setMinimumHeight(BUTTON_HEIGHT)
        self.setMinimumWidth(STUDIO_HIT)
