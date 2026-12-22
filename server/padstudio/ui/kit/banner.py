from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from .icon import Icon


class Banner(QFrame):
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
        self.setProperty("role", "banner")
        self.setProperty("variant", variant)
        self.setAccessibleName(message)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)
        self.icon = Icon(
            "circle-dot" if variant == "info" else "app-window",
            16,
            "warning" if variant == "warning" else "accent",
            self,
            theme_manager,
        )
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
