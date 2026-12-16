from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from ..metrics import (
    ISLAND_PEEK_SIZE,
    ISLAND_BORDER_WIDTH,
    ISLAND_MAX_ART_BYTES,
    ISLAND_PERCENT_SCALE,
    ISLAND_PREVIEW_ARTIST_HEIGHT,
    ISLAND_PREVIEW_ARTIST_Y,
    ISLAND_PREVIEW_ART_SIZE,
    ISLAND_PREVIEW_ART_X,
    ISLAND_PREVIEW_ART_Y,
    ISLAND_PREVIEW_BORDER_ALPHA,
    ISLAND_PREVIEW_BUTTON_INSET_X,
    ISLAND_PREVIEW_BUTTON_INSET_Y,
    ISLAND_PREVIEW_BUTTON_MID_Y,
    ISLAND_PREVIEW_BUTTON_TIP_X,
    ISLAND_PREVIEW_BUTTON_TIP_Y,
    ISLAND_PREVIEW_CONTROL_SIZE,
    ISLAND_PREVIEW_CONTROL_X,
    ISLAND_PREVIEW_CONTROL_Y,
    ISLAND_PREVIEW_DEMO_DURATION,
    ISLAND_PREVIEW_DEMO_POSITION,
    ISLAND_PREVIEW_PROGRESS_HEIGHT,
    ISLAND_PREVIEW_PROGRESS_Y,
    ISLAND_PREVIEW_TITLE_HEIGHT,
    ISLAND_PREVIEW_TITLE_Y,
    ISLAND_PREVIEW_TEXT_RIGHT_RESERVE,
    ISLAND_PREVIEW_TEXT_X,
    ISLAND_PEEK_SIZE,
)
from ..strings import text


class IslandPreview(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setAccessibleName(text("looks_demo_track"))
        self.setAccessibleDescription(text("looks_demo_artist"))
        self.setMinimumSize(0, 0)
        self.setMaximumHeight(ISLAND_PEEK_SIZE[1])
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._title = text("looks_demo_track")
        self._artist = text("looks_demo_artist")
        self._art: QPixmap | None = None
        self._position = ISLAND_PREVIEW_DEMO_POSITION
        self._duration = ISLAND_PREVIEW_DEMO_DURATION
        self.theme_manager.theme_changed.connect(self.update)

    def set_content(
        self,
        title: str,
        artist: str,
        art: QPixmap | None = None,
        position: int = 0,
        duration: int = 0,
    ) -> None:
        self._title = title or text("nothing_playing")
        self._artist = artist
        self._art = art
        self._position = max(0, position)
        self._duration = max(0, duration)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = theme.shape.large
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["island"]))
        painter.drawRoundedRect(rect, radius, radius)
        border = QColor(colors["on_island"])
        border.setAlpha(
            round(
                255 * ISLAND_PREVIEW_BORDER_ALPHA / ISLAND_PERCENT_SCALE
            )
        )
        painter.setPen(QColor(border))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            rect.adjusted(
                ISLAND_BORDER_WIDTH / 2,
                ISLAND_BORDER_WIDTH / 2,
                -ISLAND_BORDER_WIDTH / 2,
                -ISLAND_BORDER_WIDTH / 2,
            ),
            radius,
            radius,
        )

        art = QRectF(
            ISLAND_PREVIEW_ART_X,
            ISLAND_PREVIEW_ART_Y,
            ISLAND_PREVIEW_ART_SIZE,
            ISLAND_PREVIEW_ART_SIZE,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.thumb.tile))
        painter.drawRoundedRect(art, theme.shape.small, theme.shape.small)
        if self._art is not None and not self._art.isNull():
            painter.save()
            art_path = QPainterPath()
            art_path.addRoundedRect(art, theme.shape.small, theme.shape.small)
            painter.setClipPath(art_path)
            painter.drawPixmap(art.toRect(), self._art)
            painter.restore()

        title_font = self.theme_manager.font("body", strong=True)
        painter.setFont(title_font)
        painter.setPen(QColor(colors["on_island"]))
        painter.drawText(
            QRectF(
                ISLAND_PREVIEW_TEXT_X,
                ISLAND_PREVIEW_TITLE_Y,
                max(1, self.width() - ISLAND_PREVIEW_TEXT_RIGHT_RESERVE),
                ISLAND_PREVIEW_TITLE_HEIGHT,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )
        painter.setFont(self.theme_manager.font("caption"))
        painter.setPen(QColor(colors["island_muted"]))
        painter.drawText(
            QRectF(
                ISLAND_PREVIEW_TEXT_X,
                ISLAND_PREVIEW_ARTIST_Y,
                max(1, self.width() - ISLAND_PREVIEW_TEXT_RIGHT_RESERVE),
                ISLAND_PREVIEW_ARTIST_HEIGHT,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._artist,
        )

        progress = QRectF(
            ISLAND_PREVIEW_TEXT_X,
            ISLAND_PREVIEW_PROGRESS_Y,
            max(1, self.width() - ISLAND_PREVIEW_TEXT_RIGHT_RESERVE),
            ISLAND_PREVIEW_PROGRESS_HEIGHT,
        )
        painter.setBrush(QColor(colors["on_island"]))
        painter.setOpacity(0.24)
        painter.drawRoundedRect(progress, 2, 2)
        painter.setOpacity(1)
        active = QRectF(progress)
        fraction = (
            min(1.0, self._position / self._duration)
            if self._duration
            else 0.0
        )
        active.setWidth(progress.width() * fraction)
        painter.setBrush(QColor(colors["accent"]))
        painter.drawRoundedRect(active, 2, 2)

        play = QRectF(
            self.width() - ISLAND_PREVIEW_CONTROL_X,
            ISLAND_PREVIEW_CONTROL_Y,
            ISLAND_PREVIEW_CONTROL_SIZE,
            ISLAND_PREVIEW_CONTROL_SIZE,
        )
        painter.setBrush(QColor(colors["accent"]))
        painter.drawEllipse(play)
        triangle = QPainterPath()
        triangle.moveTo(
            play.x() + ISLAND_PREVIEW_BUTTON_INSET_X,
            play.y() + ISLAND_PREVIEW_BUTTON_INSET_Y,
        )
        triangle.lineTo(
            play.x() + ISLAND_PREVIEW_BUTTON_TIP_X,
            play.y() + ISLAND_PREVIEW_BUTTON_MID_Y,
        )
        triangle.lineTo(
            play.x() + ISLAND_PREVIEW_BUTTON_INSET_X,
            play.y() + ISLAND_PREVIEW_BUTTON_TIP_Y,
        )
        triangle.closeSubpath()
        painter.setBrush(QColor(colors["on_accent"]))
        painter.drawPath(triangle)

    @staticmethod
    def decode_art(encoded: str) -> QPixmap | None:
        import base64

        if not encoded or len(encoded) > ((ISLAND_MAX_ART_BYTES + 2) // 3) * 4:
            return None
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            return None
        if len(raw) > ISLAND_MAX_ART_BYTES:
            return None
        pixmap = QPixmap()
        return pixmap if pixmap.loadFromData(raw) else None
