from __future__ import annotations

import base64

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...metrics import (
    ISLAND_HIT,
    ISLAND_MAX_ART_BYTES,
    ISLAND_NOW_ART_SIZE,
    ISLAND_TRACK_PEEK_DURATION_MS,
)
from ...services.models import MediaSnapshot, Snapshot
from ...strings import text
from ..state import PeekRequest


class NowModule(QWidget):
    def __init__(self, worker=None, theme_manager=None, parent=None) -> None:
        super().__init__(parent)
        self.worker = worker
        self.theme_manager = theme_manager
        if theme_manager is not None:
            theme_manager.theme_changed.connect(self.update)
        self.media = MediaSnapshot()
        self.art = QLabel()
        self.art.setFixedSize(ISLAND_NOW_ART_SIZE, ISLAND_NOW_ART_SIZE)
        self.art.setAccessibleName(text("now_art_name"))
        self.title = QLabel(text("nothing_playing"))
        self.title.setAccessibleName(text("now_track_title"))
        self.artist = QLabel()
        self.artist.setAccessibleName(text("now_artist"))
        track = QHBoxLayout()
        track.setContentsMargins(0, 0, 0, 0)
        track.addWidget(self.art)
        labels = QVBoxLayout()
        labels.setContentsMargins(0, 0, 0, 0)
        labels.addWidget(self.title)
        labels.addWidget(self.artist)
        track.addLayout(labels, 1)

        self.position = QLabel()
        self.position.setAccessibleName(text("now_position_name"))
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.setTracking(False)
        self.seek.setMinimumHeight(ISLAND_HIT)
        self.seek.setAccessibleName(text("now_seek_name"))
        self.seek.setAccessibleDescription(text("now_seek_description"))
        self.seek.sliderReleased.connect(self._seek)
        seek_row = QHBoxLayout()
        seek_row.setContentsMargins(0, 0, 0, 0)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.position)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        for key, action in (
            ("now_previous", "prev"),
            ("now_play_pause", "playpause"),
            ("now_next", "next"),
        ):
            button = QPushButton(text(key))
            button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
            button.setProperty("role", "island-media-action")
            button.setAccessibleName(text(key))
            button.setAccessibleDescription(text(f"{key}_description"))
            button.clicked.connect(
                lambda checked=False, selected=action: self._media(selected)
            )
            controls.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(track)
        layout.addLayout(seek_row)
        layout.addLayout(controls)

    def paintEvent(self, event) -> None:
        # Soft painted radial halo behind the album art (M37).  Drawn on the
        # module rather than a graphics effect so it costs nothing while hidden.
        if self.theme_manager is not None:
            colors = self.theme_manager.theme.colors
            glow = QColor(colors.get("glow", colors["accent"]))
            if glow.isValid():
                art = QRectF(self.art.geometry())
                center = QPointF(art.center())
                gradient = QRadialGradient(
                    center, max(art.width(), art.height()) * 0.95,
                )
                gradient.setColorAt(
                    0.0, QColor(glow.red(), glow.green(), glow.blue(), 110),
                )
                gradient.setColorAt(
                    0.55, QColor(glow.red(), glow.green(), glow.blue(), 46),
                )
                gradient.setColorAt(
                    1.0, QColor(glow.red(), glow.green(), glow.blue(), 0),
                )
                painter = QPainter(self)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(gradient))
                painter.drawEllipse(art.adjusted(-12, -12, 12, 12))
                painter.end()
        super().paintEvent(event)

    def glance(self) -> tuple[str, int, str]:
        if not self.media.title:
            return text("nothing_playing"), 0, text("island_now_icon")
        priority = 60 if self.media.status == "playing" else 0
        return self.media.title, priority, text("island_now_icon")

    def update_snapshot(self, snapshot: Snapshot) -> None:
        media = snapshot.media
        self.media = media
        self.title.setText(media.title or text("nothing_playing"))
        self.artist.setText(media.artist)
        duration = self._valid_time(media.duration_ms)
        position = self._valid_time(media.position_ms)
        self.seek.blockSignals(True)
        if duration > 0:
            self.seek.setRange(0, duration)
            self.seek.setValue(min(duration, position))
            self.seek.setEnabled(True)
        else:
            self.seek.setRange(0, 0)
            self.seek.setEnabled(False)
        self.seek.blockSignals(False)
        self.position.setText(
            f"{self._format_time(position)} / {self._format_time(duration)}"
        )
        self._show_art(media.art)

    @staticmethod
    def peek_request(previous: Snapshot, current: Snapshot) -> PeekRequest | None:
        before = previous.media
        after = current.media
        before_id = before.track_id or (
            (before.title, before.artist)
            if before.title or before.artist
            else ""
        )
        after_id = after.track_id or (
            (after.title, after.artist)
            if after.title or after.artist
            else ""
        )
        if (
            after.available
            and after_id
            and before_id != after_id
        ):
            return PeekRequest(
                "now", 60, ISLAND_TRACK_PEEK_DURATION_MS,
            )
        return None

    @staticmethod
    def _valid_time(value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            return 0
        return max(0, value)

    @staticmethod
    def _format_time(milliseconds: int) -> str:
        seconds = milliseconds // 1000
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes}:{seconds:02d}"

    def _show_art(self, encoded: str) -> None:
        self.art.clear()
        max_encoded = ((ISLAND_MAX_ART_BYTES + 2) // 3) * 4
        if not encoded or len(encoded) > max_encoded:
            return
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            return
        if len(raw) > ISLAND_MAX_ART_BYTES:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(raw):
            self.art.setPixmap(pixmap.scaled(
                ISLAND_NOW_ART_SIZE,
                ISLAND_NOW_ART_SIZE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def _media(self, action: str) -> None:
        if self.worker is not None:
            self.worker.request({"t": "media", "a": action})

    def _seek(self) -> None:
        if self.worker is not None:
            self.worker.request({
                "t": "media", "a": "seek", "pos": self.seek.value(),
            })
