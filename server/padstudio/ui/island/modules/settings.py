from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...kit.segmented import SegmentedControl
from ...metrics import (
    ISLAND_HIT,
    ISLAND_PAGE_HEIGHTS,
    ISLAND_SCALE_MAX,
    ISLAND_SCALE_MIN,
    ISLAND_TEMPORARY_HIDE_MS,
)
from ...services.models import Snapshot
from ...strings import text
from ..styles import STYLE_IDS


_MOTION_VALUES = ("system", "on", "off")


class SettingsModule(QWidget):
    """Quick Island settings using the same store as the Island page (M33.5)."""

    setting_changed = Signal(str, object)
    hide_requested = Signal()
    hidden_changed = Signal(bool)
    open_studio_requested = Signal()

    def __init__(self, settings, parent=None, *, now=time.monotonic) -> None:
        super().__init__(parent)
        self._now = now
        self._syncing = False
        self._hidden_until: float | None = None
        self.style_buttons: dict[str, QPushButton] = {}
        self.style_group = QButtonGroup(self)
        self.style_group.setExclusive(True)
        style_grid = QGridLayout()
        style_grid.setContentsMargins(0, 0, 0, 0)
        style_grid.setHorizontalSpacing(4)
        style_grid.setVerticalSpacing(4)
        for index, style_id in enumerate(STYLE_IDS):
            button = QPushButton(text(f"island_style_{style_id}"))
            button.setCheckable(True)
            button.setProperty("role", "icon-chip")
            button.setFixedHeight(ISLAND_HIT)
            button.setAccessibleName(text(f"island_style_{style_id}"))
            button.setToolTip(text(f"island_style_{style_id}_description"))
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.clicked.connect(
                lambda checked=False, selected=style_id:
                self._style_clicked(selected)
            )
            self.style_group.addButton(button)
            self.style_buttons[style_id] = button
            style_grid.addWidget(button, index // 5, index % 5)

        self.size_label = QLabel(text("island_settings_size"))
        self.size_label.setAccessibleName(self.size_label.text())
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(ISLAND_SCALE_MIN, ISLAND_SCALE_MAX)
        self.scale_slider.setSingleStep(5)
        self.scale_slider.setPageStep(5)
        self.scale_slider.setTracking(False)
        self.scale_slider.setMinimumHeight(ISLAND_HIT)
        self.scale_slider.setAccessibleName(text("island_settings_size"))
        self.scale_slider.setAccessibleDescription(
            text("island_settings_size_description")
        )
        self.scale_value = QLabel("100%")
        self.scale_value.setAccessibleName(text("island_settings_size"))
        self.scale_slider.valueChanged.connect(self._scale_changed)
        size_row = QHBoxLayout()
        size_row.setContentsMargins(0, 0, 0, 0)
        size_row.addWidget(self.size_label)
        size_row.addWidget(self.scale_slider, 1)
        size_row.addWidget(self.scale_value)

        self.motion_label = QLabel(text("island_settings_motion"))
        self.motion_label.setAccessibleName(self.motion_label.text())
        self.motion = SegmentedControl([
            text("island_motion_system"),
            text("island_motion_on"),
            text("island_motion_off"),
        ])
        self.motion.setAccessibleName(text("island_settings_motion"))
        for index, button in enumerate(self.motion.buttons):
            button.setAccessibleName(button.text())
            button.clicked.connect(
                lambda checked=False, selected=index:
                self._motion_clicked(selected)
            )
        self.motion.setFixedHeight(ISLAND_HIT + 2)
        for button in self.motion.buttons:
            button.setFixedHeight(ISLAND_HIT)
        motion_row = QHBoxLayout()
        motion_row.setContentsMargins(0, 0, 0, 0)
        motion_row.addWidget(self.motion_label)
        motion_row.addWidget(self.motion, 1)

        self.hide_button = QPushButton(text("island_settings_hide_hour"))
        self.hide_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.hide_button.setAccessibleName(self.hide_button.text())
        self.hide_button.setAccessibleDescription(
            text("island_settings_hide_hour_description")
        )
        self.hide_button.clicked.connect(self.hide_for_hour)
        self.open_studio_button = QPushButton(text("island_open_studio"))
        self.open_studio_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.open_studio_button.setAccessibleName(
            self.open_studio_button.text()
        )
        self.open_studio_button.clicked.connect(
            self.open_studio_requested.emit
        )
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addWidget(self.hide_button, 1)
        actions.addWidget(self.open_studio_button, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addLayout(style_grid)
        layout.addLayout(size_row)
        layout.addLayout(motion_row)
        layout.addLayout(actions)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(ISLAND_TEMPORARY_HIDE_MS)
        self._hide_timer.timeout.connect(self._hide_expired)
        self.sync_settings(settings)

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["settings"]

    def glance(self) -> tuple[str, int, str]:
        return text("island_module_settings"), 0, text("island_settings_icon")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def sync_settings(self, settings) -> None:
        self._syncing = True
        try:
            current_style = settings.get("island_style")
            for style_id, button in self.style_buttons.items():
                button.setChecked(style_id == current_style)
            self.scale_slider.blockSignals(True)
            self.scale_slider.setValue(settings.get("island_scale"))
            self.scale_slider.blockSignals(False)
            self.scale_value.setText(
                f"{settings.get('island_scale')}%"
            )
            current_motion = settings.get("ui_reduce_motion")
            for value, button in zip(_MOTION_VALUES, self.motion.buttons):
                button.setChecked(value == current_motion)
        finally:
            self._syncing = False

    def hide_for_hour(self, now: float | None = None) -> bool:
        """Hide in memory only; the setting is never written (M33.5)."""
        if self.is_hidden(now):
            return False
        current = self._now() if now is None else float(now)
        self._hidden_until = current + ISLAND_TEMPORARY_HIDE_MS / 1000.0
        self.hide_button.setText(text("island_settings_hide_hour_active"))
        self._hide_timer.start()
        self.hide_requested.emit()
        self.hidden_changed.emit(True)
        return True

    def is_hidden(self, now: float | None = None) -> bool:
        if self._hidden_until is None:
            return False
        current = self._now() if now is None else float(now)
        return current < self._hidden_until

    def stop(self) -> None:
        self._hide_timer.stop()

    def _hide_expired(self) -> None:
        self._hidden_until = None
        self.hide_button.setText(text("island_settings_hide_hour"))
        self.hidden_changed.emit(False)

    def _style_clicked(self, style_id: str) -> None:
        if self._syncing:
            return
        button = self.style_buttons[style_id]
        if not button.isChecked():
            button.setChecked(True)
        self.setting_changed.emit("island_style", style_id)

    def _scale_changed(self, value: int) -> None:
        self.scale_value.setText(f"{value}%")
        if self._syncing:
            return
        self.setting_changed.emit("island_scale", value)

    def _motion_clicked(self, index: int) -> None:
        if self._syncing:
            return
        self.setting_changed.emit("ui_reduce_motion", _MOTION_VALUES[index])
