from PySide6.QtWidgets import QPushButton
from ..metrics import NAV_ITEM_HEIGHT


class NavItem(QPushButton):
    def __init__(self, text: str, icon_name: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setAccessibleName(text)
        self.setAccessibleDescription(f"{icon_name} navigation item")
        self.setMinimumHeight(NAV_ITEM_HEIGHT)
