from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class EmptyState(QWidget):
    def __init__(self, title: str, description: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        layout = QVBoxLayout(self)
        title_label = QLabel(title)
        title_label.setAccessibleName(title)
        layout.addWidget(title_label)
        if description:
            detail = QLabel(description)
            detail.setAccessibleName(description)
            layout.addWidget(detail)
