from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from ..metrics import STUDIO_HIT


class SettingsRow(QFrame):
    def __init__(self, title: str, description: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setMinimumHeight(56)
        layout = QHBoxLayout(self)
        text = QWidget()
        from PySide6.QtWidgets import QVBoxLayout
        text_layout = QVBoxLayout(text)
        title_label = QLabel(title)
        title_label.setAccessibleName(title)
        text_layout.addWidget(title_label)
        if description:
            description_label = QLabel(description)
            description_label.setAccessibleName(description)
            text_layout.addWidget(description_label)
        layout.addWidget(text)
