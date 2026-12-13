from PySide6.QtWidgets import QCheckBox

from ..metrics import STUDIO_HIT, TOGGLE_HEIGHT


class Toggle(QCheckBox):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setAccessibleName(text or "Toggle")
        self.setAccessibleDescription("On or off")
        self.setMinimumHeight(max(28, TOGGLE_HEIGHT))
        self.setMinimumWidth(STUDIO_HIT)
