from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from ..metrics import COMPACT_GAP, ICON_SIZE, SPACING
from .icon import Icon


_VARIANTS = {
    "info": ("circle-dot", "accent"),
    "warning": ("app-window", "warning"),
    "error": ("wrench", "danger"),
}


class Banner(QFrame):
    """Info, warning or error banner with icon, message and action buttons."""

    def __init__(
        self,
        message: str,
        theme_manager,
        actions: tuple[tuple[str, Callable[[], None]], ...] = (),
        parent=None,
        *,
        variant: str = "info",
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.variant = variant if variant in _VARIANTS else "info"
        icon_name, icon_role = _VARIANTS[self.variant]
        self.setProperty("role", "banner")
        self.setProperty("variant", self.variant)
        self.setAccessibleName(message)
        self.setAccessibleDescription(f"{self.variant}: {message}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACING[2], SPACING[1], SPACING[2], SPACING[1])
        layout.setSpacing(COMPACT_GAP)
        self.icon = Icon(icon_name, ICON_SIZE, icon_role, self, theme_manager)
        layout.addWidget(self.icon)
        self.message = QLabel(message, self)
        self.message.setWordWrap(True)
        self.message.setAccessibleName(message)
        layout.addWidget(self.message, 1)
        self.buttons: list[QPushButton] = []
        for label, callback in actions:
            button = QPushButton(label, self)
            button.setAccessibleName(label)
            button.clicked.connect(callback)
            layout.addWidget(button)
            self.buttons.append(button)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(self._theme_changed)

    def _theme_changed(self, _theme) -> None:
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_variant(self, variant: str) -> None:
        self.variant = variant if variant in _VARIANTS else "info"
        icon_name, icon_role = _VARIANTS[self.variant]
        self.setProperty("variant", self.variant)
        self.icon.set_icon(icon_name)
        self.icon.set_role(icon_role)
        self.style().unpolish(self)
        self.style().polish(self)
        self.setAccessibleDescription(f"{self.variant}: {self.message.text()}")
        self.update()
