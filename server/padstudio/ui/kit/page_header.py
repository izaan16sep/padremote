from PySide6.QtWidgets import QVBoxLayout, QWidget, QLabel


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        layout = QVBoxLayout(self)
        self.title_label = QLabel(title)
        self.title_label.setAccessibleName(title)
        layout.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setAccessibleName(subtitle)
        self.subtitle_label.setProperty("role", "muted")
        if subtitle:
            layout.addWidget(self.subtitle_label)

    @property
    def labels(self) -> tuple[QLabel, QLabel]:
        return self.title_label, self.subtitle_label

    def set_text(self, title: str, subtitle: str) -> None:
        self.title_label.setText(title)
        self.title_label.setAccessibleName(title)
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setAccessibleName(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))
