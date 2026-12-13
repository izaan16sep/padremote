from PySide6.QtWidgets import QVBoxLayout, QWidget, QLabel


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        layout = QVBoxLayout(self)
        title_label = QLabel(title)
        title_label.setAccessibleName(title)
        layout.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setAccessibleName(subtitle)
            layout.addWidget(subtitle_label)
