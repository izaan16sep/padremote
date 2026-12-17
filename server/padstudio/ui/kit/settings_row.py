from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QLabel, QVBoxLayout, QWidget,
)

from ..metrics import STUDIO_HIT


class SettingsRow(QFrame):
    WRAP_WIDTH = 760

    def __init__(self, title: str, description: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setProperty("role", "settings-row")
        self.setMinimumHeight(STUDIO_HIT)
        layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        self._layout = layout
        self.text_content = QWidget(self)
        text_layout = QVBoxLayout(self.text_content)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        title_label = QLabel(title)
        title_label.setAccessibleName(title)
        title_label.setWordWrap(True)
        text_layout.addWidget(title_label)
        if description:
            description_label = QLabel(description)
            description_label.setAccessibleName(description)
            description_label.setWordWrap(True)
            description_label.setProperty("role", "muted")
            text_layout.addWidget(description_label)
        layout.addWidget(self.text_content, 1)

    def hasHeightForWidth(self) -> bool:
        return self._layout.hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:
        return max(STUDIO_HIT, self._layout.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, max(STUDIO_HIT, self._layout.minimumSize().height()))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        compact = self.width() < self.WRAP_WIDTH
        direction = (
            QBoxLayout.Direction.TopToBottom if compact
            else QBoxLayout.Direction.LeftToRight
        )
        if self._layout.direction() != direction:
            self._layout.setDirection(direction)
            self.updateGeometry()
        minimum_width = 0 if compact else 220
        if self.text_content.minimumWidth() != minimum_width:
            self.text_content.setMinimumWidth(minimum_width)
        self._layout.setStretch(0, 0 if compact else 1)
        for index in range(1, self._layout.count()):
            item = self._layout.itemAt(index)
            if item is not None and item.widget() is not None:
                self._layout.setAlignment(
                    item.widget(),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                )
