from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QPushButton, QWidget,
)

from ..metrics import STUDIO_HIT


class SegmentedControl(QWidget):
    def __init__(self, values: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Segmented control")
        self.setProperty("role", "segmented")
        self.setMaximumWidth(320)
        self.setFixedHeight(34)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = []
        for index, value in enumerate(values):
            button = QPushButton(value)
            button.setCheckable(True)
            button.setProperty("role", "segment")
            button.setAccessibleName(value)
            button.setFixedHeight(30)
            button.setMinimumWidth(STUDIO_HIT)
            button.installEventFilter(self)
            if index == 0:
                button.setChecked(True)
            self.group.addButton(button)
            layout.addWidget(button)
            self.buttons.append(button)
            button.toggled.connect(self._sync_tab_focus)
        self._sync_tab_focus()

    def _sync_tab_focus(self, _checked: bool = False) -> None:
        for button in self.buttons:
            button.setFocusPolicy(
                Qt.FocusPolicy.StrongFocus if button.isChecked()
                else Qt.FocusPolicy.NoFocus
            )

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.KeyPress and watched in self.buttons:
            if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                index = self.buttons.index(watched)
                step = -1 if event.key() == Qt.Key.Key_Left else 1
                for offset in range(1, len(self.buttons) + 1):
                    target = (index + step * offset) % len(self.buttons)
                    if self.buttons[target].isEnabled():
                        self.buttons[target].setFocus(
                            Qt.FocusReason.TabFocusReason,
                        )
                        self.buttons[target].click()
                        return True
        return super().eventFilter(watched, event)
