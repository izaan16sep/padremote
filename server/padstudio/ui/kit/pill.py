from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from ..metrics import COMPACT_GAP, PILL_DOT_SIZE, PILL_HEIGHT, SPACING, STUDIO_HIT


class Pill(QFrame):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setProperty("role", "pill")
        self.setAccessibleName(text)
        self.setMinimumHeight(PILL_HEIGHT)
        self.setMinimumWidth(STUDIO_HIT)
        self.status_dot = QFrame(self)
        self.status_dot.setProperty("role", "status-dot")
        self.status_dot.setFixedSize(PILL_DOT_SIZE, PILL_DOT_SIZE)
        self.status_dot.setVisible(False)
        self.label = QLabel(text, self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(
            COMPACT_GAP, SPACING[0], COMPACT_GAP, SPACING[0],
        )
        layout.setSpacing(COMPACT_GAP)
        layout.addWidget(self.status_dot)
        layout.addWidget(self.label)

    def setText(self, text: str) -> None:
        self.label.setText(text)
        self.setAccessibleName(text)

    def text(self) -> str:
        return self.label.text()

    def set_status(self, status: str | None) -> None:
        self.status_dot.setProperty("status", status or "")
        self.status_dot.setVisible(status is not None)
        self.status_dot.style().unpolish(self.status_dot)
        self.status_dot.style().polish(self.status_dot)
