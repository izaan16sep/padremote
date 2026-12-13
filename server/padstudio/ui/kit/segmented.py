from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from ..metrics import SEGMENT_HEIGHT, STUDIO_HIT


class SegmentedControl(QWidget):
    def __init__(self, values: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Segmented control")
        self.setMinimumHeight(36)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = []
        for index, value in enumerate(values):
            button = QPushButton(value)
            button.setCheckable(True)
            button.setAccessibleName(value)
            button.setMinimumHeight(SEGMENT_HEIGHT)
            button.setMinimumWidth(STUDIO_HIT)
            if index == 0:
                button.setChecked(True)
            self.group.addButton(button)
            layout.addWidget(button)
            self.buttons.append(button)
