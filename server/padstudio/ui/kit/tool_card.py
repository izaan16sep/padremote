from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from ...core.tool_rules import primary_action_for_state
from ..metrics import BUTTON_HEIGHT, COMPACT_GAP, SPACING, TOOL_ICON_SIZE
from ..strings import text
from .button import Button
from .icon import Icon
from .status_chip import StatusChip


class ToolCard(QFrame):
    """One tool row card: icon, name, one-line summary, StatusChip and one action."""

    actionTriggered = Signal(str, str)

    def __init__(
        self,
        tool_id: str,
        name: str,
        description: str,
        theme_manager,
        *,
        status: str = "not_installed",
        can_stop: bool = True,
        supports_start: bool = True,
        icon_name: str = "wrench",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.tool_id = tool_id
        self.can_stop = can_stop
        self.supports_start = supports_start
        self.theme_manager = theme_manager
        self.setObjectName(f"tool-card-{tool_id}")
        self.setProperty("role", "card")
        self.setAccessibleName(name)
        self.setAccessibleDescription(description)
        self.setMinimumHeight(BUTTON_HEIGHT * 3)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING[3], SPACING[2], SPACING[3], SPACING[2])
        layout.setSpacing(COMPACT_GAP)

        top = QHBoxLayout()
        top.setSpacing(COMPACT_GAP)
        self.icon = Icon(icon_name, TOOL_ICON_SIZE, "accent", self, theme_manager)
        top.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self.name_label = QLabel(name, self)
        self.name_label.setWordWrap(True)
        self.name_label.setAccessibleName(name)
        font = QFont(self.name_label.font())
        font.setWeight(QFont.Weight.DemiBold)
        self.name_label.setFont(font)
        top.addWidget(self.name_label, 1)

        self.status_chip = StatusChip(status, theme_manager, self)
        top.addWidget(self.status_chip, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        self.description_label = QLabel(description, self)
        self.description_label.setWordWrap(True)
        self.description_label.setProperty("role", "muted")
        self.description_label.setAccessibleName(description)
        layout.addWidget(self.description_label)

        bottom = QHBoxLayout()
        bottom.setSpacing(COMPACT_GAP)
        self.note_label = QLabel("", self)
        self.note_label.setWordWrap(True)
        self.note_label.setProperty("role", "muted")
        self.note_label.setVisible(False)
        bottom.addWidget(self.note_label, 1)

        self.action_button = Button(text("tool_action_start"), "primary", self)
        self.action_button.setProperty("role", "primary")
        self.action_button.setMinimumHeight(BUTTON_HEIGHT)
        self.action_button.setObjectName(f"tool-action-{tool_id}")
        self.action_button.clicked.connect(self._emit_action)
        bottom.addWidget(self.action_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(bottom)

        self.action_id = "start"
        self.set_status(status)
        theme_manager.theme_changed.connect(self.update)

    def _emit_action(self) -> None:
        self.actionTriggered.emit(self.tool_id, self.action_id)

    def set_status(self, status: str, note: str = "") -> None:
        self._state = status
        self.status_chip.set_status(status)
        action, label_key, enabled = primary_action_for_state(
            status, can_stop=self.can_stop, supports_start=self.supports_start,
            tool_id=self.tool_id,
        )
        self.action_id = action
        label = text(label_key)
        self.action_button.setText(label)
        self.action_button.setAccessibleName(label)
        self.action_button.setAccessibleDescription(
            f"{self.name_label.text()}: {label}"
        )
        self.action_button.setEnabled(enabled)
        no_stop_note = (
            status == "running" and not self.can_stop
            and self.tool_id != "padremote_island"
        )
        message = note or (text("tool_running_no_stop") if no_stop_note else "")
        self.note_label.setText(message)
        self.note_label.setAccessibleName(message)
        self.note_label.setAccessibleDescription(message)
        self.note_label.setVisible(bool(message))
        self.action_button.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed,
        )
        self.updateGeometry()

    def status(self) -> str:
        return self._state

    def set_busy(self, busy: bool) -> None:
        self.action_button.setEnabled(not busy)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
