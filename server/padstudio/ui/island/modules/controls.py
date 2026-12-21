from __future__ import annotations

import math
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...kit.icon import Icon
from ...metrics import (
    ISLAND_CONTROL_PEEK_MS,
    ISLAND_CONTROL_PEEK_PRIORITY,
    ISLAND_CONTROL_SEND_INTERVAL_MS,
    ISLAND_HIT,
    ISLAND_PAGE_HEIGHTS,
)
from ...services.models import Snapshot
from ...strings import text
from ..state import PeekRequest


class ControlsModule(QWidget):
    """Volume, mute and media transport with read-only brightness (M33.5)."""

    changed = Signal()

    def __init__(
        self,
        worker=None,
        parent=None,
        *,
        now=time.monotonic,
        audio=None,
    ) -> None:
        super().__init__(parent)
        self.worker = worker
        self.audio = audio
        self._now = now
        self.volume = 0
        self.muted = False
        self._last_sent_at = -math.inf
        self._changed_until = -math.inf
        self._pending_value: int | None = None
        self.volume_glyph = Icon("volume-2", 16, "muted", parent=self)
        self.volume_label = QLabel(text("island_controls_volume"))
        self.volume_label.setAccessibleName(text("island_controls_volume"))
        self.volume_value = QLabel("0%")
        self.volume_value.setAccessibleName(text("island_controls_volume"))
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setTracking(True)
        self.volume_slider.setMinimumWidth(44)
        self.volume_slider.setMinimumHeight(ISLAND_HIT)
        self.volume_slider.setAccessibleName(text("island_controls_volume"))
        self.volume_slider.setAccessibleDescription(
            text("island_controls_volume_description")
        )
        self.volume_slider.valueChanged.connect(self._volume_moved)
        self.volume_slider.sliderReleased.connect(self._volume_released)
        self.mute = QPushButton(text("island_controls_mute"))
        self.mute.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.mute.setAccessibleName(self.mute.text())
        self.mute.setAccessibleDescription(
            text("island_controls_mute_description")
        )
        self.mute.clicked.connect(self._toggle_mute)
        volume_row = QHBoxLayout()
        volume_row.setContentsMargins(0, 0, 0, 0)
        volume_row.addWidget(self.volume_glyph)
        volume_row.addWidget(self.volume_label)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.volume_value)
        volume_row.addWidget(self.mute)

        self.brightness_glyph = Icon("sun", 16, "muted", parent=self)
        self.brightness_label = QLabel(
            text("island_controls_brightness_read_only")
        )
        self.brightness_label.setAccessibleName(self.brightness_label.text())
        self.brightness_label.setProperty("role", "muted")
        self.brightness_value = QLabel(text("not_available"))
        self.brightness_value.setAccessibleName(text("island_controls_brightness"))
        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setTracking(False)
        self.brightness.setEnabled(False)
        self.brightness.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.brightness.setMinimumWidth(44)
        self.brightness.setMinimumHeight(ISLAND_HIT)
        self.brightness.setAccessibleName(text("island_controls_brightness"))
        self.brightness.setAccessibleDescription(
            text("island_controls_brightness_read_only")
        )
        brightness_row = QHBoxLayout()
        brightness_row.setContentsMargins(0, 0, 0, 0)
        brightness_row.addWidget(self.brightness_glyph)
        brightness_row.addWidget(self.brightness_label)
        brightness_row.addWidget(self.brightness, 1)
        brightness_row.addWidget(self.brightness_value)

        media_row = QHBoxLayout()
        media_row.setContentsMargins(0, 0, 0, 0)
        for key, action in (
            ("island_controls_previous", "prev"),
            ("island_controls_play_pause", "playpause"),
            ("island_controls_next", "next"),
        ):
            button = QPushButton(text(key))
            button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
            button.setProperty("role", "island-media-action")
            button.setAccessibleName(text(key))
            button.setAccessibleDescription(text(f"{key}_description"))
            button.clicked.connect(
                lambda checked=False, selected=action: self._media(selected)
            )
            media_row.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(volume_row)
        layout.addLayout(brightness_row)
        layout.addLayout(media_row)
        self.send_timer = QTimer(self)
        self.send_timer.setSingleShot(True)
        self.send_timer.timeout.connect(self._flush_volume)
        self.changed_timer = QTimer(self)
        self.changed_timer.setSingleShot(True)
        self.changed_timer.setInterval(ISLAND_CONTROL_PEEK_MS)
        self.changed_timer.timeout.connect(self.changed.emit)
        self._update_volume_labels()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["controls"]

    def glance(self) -> tuple[str, int, str]:
        priority = (
            ISLAND_CONTROL_PEEK_PRIORITY
            if self._now() < self._changed_until
            else 0
        )
        return (
            f"{text('island_controls_volume')} {self.volume}%",
            priority,
            text("island_controls_icon"),
        )

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self.set_volume(snapshot.media.volume, self.muted)

    def set_volume(self, value: object, muted: bool | None = None) -> None:
        self._set_volume(value, muted)

    def set_brightness(self, value: object) -> None:
        available = (
            isinstance(value, int)
            and not isinstance(value, bool)
            and 0 <= value <= 100
        )
        self.brightness.blockSignals(True)
        if available:
            self.brightness.setValue(value)
            self.brightness_value.setText(f"{value}%")
        else:
            self.brightness.setValue(0)
            self.brightness_value.setText(text("not_available"))
        self.brightness.blockSignals(False)

    @staticmethod
    def peek_request(
        previous: Snapshot, current: Snapshot,
    ) -> PeekRequest | None:
        if previous.media.volume != current.media.volume:
            return PeekRequest(
                "controls",
                ISLAND_CONTROL_PEEK_PRIORITY,
                ISLAND_CONTROL_PEEK_MS,
            )
        return None

    def peek_text(self) -> str:
        return f"{text('island_controls_volume')} {self.volume}%"

    def stop(self) -> None:
        self.send_timer.stop()
        self.changed_timer.stop()
        self._pending_value = None

    def _set_volume(self, value: object, muted: bool | None = None) -> None:
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 100
        ):
            return
        self.volume = value
        if muted is not None:
            self.muted = bool(muted)
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(self.volume)
        self.volume_slider.blockSignals(False)
        self._update_volume_labels()

    def _update_volume_labels(self) -> None:
        self.volume_value.setText(f"{self.volume}%")
        self.volume_value.setAccessibleName(
            f"{text('island_controls_volume')} {self.volume}%"
        )
        self.volume_glyph.set_icon("volume-x" if self.muted else "volume-2")
        label_key = "island_controls_unmute" if self.muted else "island_controls_mute"
        self.mute.setText(text(label_key))
        self.mute.setAccessibleName(self.mute.text())

    def _mark_changed(self) -> None:
        self._changed_until = (
            self._now() + ISLAND_CONTROL_PEEK_MS / 1000.0
        )
        self.changed_timer.start(ISLAND_CONTROL_PEEK_MS)

    def _volume_moved(self, value: int) -> None:
        self.volume = value
        self._mark_changed()
        self._update_volume_labels()
        now = self._now()
        elapsed = now - self._last_sent_at
        interval = ISLAND_CONTROL_SEND_INTERVAL_MS / 1000.0
        if elapsed >= interval:
            self._last_sent_at = now
            self._pending_value = None
            self.send_timer.stop()
            self._send_volume(value)
        else:
            self._pending_value = value
            delay_ms = max(1, round((interval - elapsed) * 1000))
            self.send_timer.start(delay_ms)
        self.changed.emit()

    def _volume_released(self) -> None:
        self.send_timer.stop()
        self._pending_value = None
        value = self.volume_slider.value()
        self._last_sent_at = self._now()
        self._send_volume(value)
        self.changed.emit()

    def _flush_volume(self) -> None:
        if self._pending_value is None:
            return
        value = self._pending_value
        self._pending_value = None
        self._last_sent_at = self._now()
        self._send_volume(value)

    def _send_volume(self, value: int | None = None) -> bool:
        selected = self.volume if value is None else int(value)
        selected = max(0, min(100, selected))
        setter = getattr(self.audio, "set_volume", None)
        if callable(setter):
            try:
                setter(selected)
            except Exception:
                pass
        elif self.worker is not None:
            self.worker.request({"t": "media", "vol": selected})
        return True

    def _toggle_mute(self) -> None:
        self.muted = not self.muted
        self._mark_changed()
        self._update_volume_labels()
        setter = getattr(self.audio, "set_mute", None)
        if callable(setter):
            try:
                setter(self.muted)
            except Exception:
                pass
        elif self.worker is not None:
            self.worker.request({
                "t": "media", "a": "mute", "v": self.muted,
            })
        self.changed.emit()

    def _media(self, action: str) -> None:
        if self.worker is not None:
            self.worker.request({"t": "media", "a": action})
