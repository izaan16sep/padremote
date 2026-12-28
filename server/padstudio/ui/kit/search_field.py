from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLineEdit

from ..metrics import SEARCH_FIELD_HEIGHT
from ..strings import text


class SearchField(QLineEdit):
    """Token-styled search input with accessible name, description and clear button."""

    search_changed = Signal(str)

    def __init__(self, placeholder: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder or text("tools_search_placeholder"))
        self.setAccessibleName(text("tools_search_placeholder"))
        self.setAccessibleDescription(text("tools_search_description"))
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(SEARCH_FIELD_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.textChanged.connect(self.search_changed.emit)
