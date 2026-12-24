from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient,
)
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
from .paint import paint_island_shell, shell_rect, style_path
from .styles import (
    bar_blocks_text,
    bar_fill_blocks,
    bar_fill_segments,
    style_font_family,
    style_for,
    style_label,
    style_radius,
)


class IslandPreview(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.spec = style_for("float")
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

    def set_style(self, style_id: object) -> None:
        self.spec = style_for(style_id)
        self.update()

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

    def _font(self, role: str, strong: bool = False) -> QFont:
        font = self.theme_manager.font(role, strong=strong)
        family = style_font_family(self.spec)
        if family:
            font.setFamily(family)
        return font

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.spec.id == "float":
            radius = theme.shape.large
            shell = rect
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
        else:
            shell = shell_rect(rect, self.spec)
            radius = style_radius(
                self.spec, "peek", self.width(), self.height(),
                theme_island_radius=theme.shape.large,
                theme_large_radius=theme.shape.large,
            )
            if self.spec.shadow:
                radius = max(0.0, radius - 3.0)
            paint_island_shell(
                painter, shell, theme, self.spec, radius,
                opacity=1.0,
                border_alpha=ISLAND_PREVIEW_BORDER_ALPHA,
            )

        art = QRectF(
            ISLAND_PREVIEW_ART_X,
            ISLAND_PREVIEW_ART_Y,
            ISLAND_PREVIEW_ART_SIZE,
            ISLAND_PREVIEW_ART_SIZE,
        )
        glow = QColor(colors.get("glow", colors["accent"]))
        if glow.isValid():
            painter.save()
            clip_path = style_path(shell, self.spec, radius)
            painter.setClipPath(clip_path)
            gradient = QRadialGradient(art.center(), art.width() * 0.95)
            gradient.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(), 110))
            gradient.setColorAt(0.55, QColor(glow.red(), glow.green(), glow.blue(), 46))
            gradient.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(art.adjusted(-12, -12, 12, 12))
            painter.restore()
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

        title_font = self._font("body", strong=True)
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
            style_label(self._title, self.spec),
        )
        painter.setFont(self._font("caption"))
        painter.setPen(QColor(colors["island_muted"]))
        painter.drawText(
            QRectF(
                ISLAND_PREVIEW_TEXT_X,
                ISLAND_PREVIEW_ARTIST_Y,
                max(1, self.width() - ISLAND_PREVIEW_TEXT_RIGHT_RESERVE),
                ISLAND_PREVIEW_ARTIST_HEIGHT,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            style_label(self._artist, self.spec),
        )

        progress = QRectF(
            ISLAND_PREVIEW_TEXT_X,
            ISLAND_PREVIEW_PROGRESS_Y,
            max(1, self.width() - ISLAND_PREVIEW_TEXT_RIGHT_RESERVE),
            ISLAND_PREVIEW_PROGRESS_HEIGHT,
        )
        fraction = (
            min(1.0, self._position / self._duration)
            if self._duration
            else 0.0
        )
        if self.spec.id == "float":
            painter.setBrush(QColor(colors["on_island"]))
            painter.setOpacity(0.24)
            painter.drawRoundedRect(progress, 2, 2)
            painter.setOpacity(1)
            active = QRectF(progress)
            active.setWidth(progress.width() * fraction)
            painter.setBrush(QColor(colors["accent"]))
            painter.drawRoundedRect(active, 2, 2)
        else:
            self._paint_style_progress(painter, progress, theme, fraction)

        play = QRectF(
            self.width() - ISLAND_PREVIEW_CONTROL_X,
            ISLAND_PREVIEW_CONTROL_Y,
            ISLAND_PREVIEW_CONTROL_SIZE,
            ISLAND_PREVIEW_CONTROL_SIZE,
        )
        painter.setOpacity(1)
        painter.setPen(Qt.PenStyle.NoPen)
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

    def _paint_style_progress(
        self, painter: QPainter, progress: QRectF, theme, fraction: float,
    ) -> None:
        colors = theme.colors
        spec = self.spec
        accent = QColor(colors.get("glow", colors["accent"]))
        on_island = QColor(colors["on_island"])
        value = round(fraction * 100)
        progress = QRectF(
            progress.left(), progress.center().y() - 3,
            progress.width(), max(4, min(10, spec.bar_height_dp)),
        )
        if spec.bar == "blocks":
            painter.setFont(QFont("Consolas", 9))
            painter.setPen(on_island)
            painter.drawText(
                progress,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                bar_blocks_text(value),
            )
            return
        if spec.bar == "segments":
            gap = 3.0
            count = 10
            width = (progress.width() - gap * (count - 1)) / count
            filled = bar_fill_segments(value)
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(count):
                seg = QRectF(
                    progress.left() + index * (width + gap),
                    progress.top(), width, progress.height(),
                )
                color = QColor(accent if index < filled else on_island)
                if index >= filled:
                    color.setAlpha(55)
                painter.setBrush(color)
                painter.drawRoundedRect(seg, 2, 2)
            return
        radius = progress.height() / 2
        track = QColor(on_island)
        track.setAlpha(60)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(progress, radius, radius)
        fill = QRectF(
            progress.left(), progress.top(),
            progress.width() * fraction, progress.height(),
        )
        if spec.bar == "glow":
            glow = QColor(accent)
            glow.setAlpha(70)
            painter.setPen(QPen(glow, 4))
            if fill.width() > 0:
                painter.drawRoundedRect(fill, radius, radius)
            painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        if fill.width() > 0:
            painter.drawRoundedRect(fill, radius, radius)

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
