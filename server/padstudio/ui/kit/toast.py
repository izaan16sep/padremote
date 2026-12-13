from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class Toast(QWidget):
    def __init__(self, text: str, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(text)
        layout = QHBoxLayout(self)
        label = QLabel(text)
        label.setAccessibleName(text)
        layout.addWidget(label)
        undo = QPushButton("Undo")
        undo.setAccessibleName("Undo")
        undo.setMinimumSize(28, 28)
        layout.addWidget(undo)
