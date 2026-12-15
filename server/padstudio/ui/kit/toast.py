from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ..strings import text


class Toast(QWidget):
    undo_requested = Signal()

    def __init__(
        self, message: str, parent=None, show_undo: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setAccessibleName(message)
        layout = QHBoxLayout(self)
        label = QLabel(message)
        label.setAccessibleName(message)
        layout.addWidget(label)
        self.undo_button = QPushButton(text("looks_undo"))
        self.undo_button.setAccessibleName(text("looks_undo"))
        self.undo_button.setMinimumSize(28, 28)
        self.undo_button.setVisible(show_undo)
        self.undo_button.clicked.connect(self.undo_requested.emit)
        layout.addWidget(self.undo_button)
