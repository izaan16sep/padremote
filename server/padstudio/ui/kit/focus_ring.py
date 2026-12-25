from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from ..metrics import THUMB_RING_PX


class _CompositeLineEditRing(QObject):
    """Paints a token accent focus ring inside spinbox/combo child line edits.

    Qt draws the outer frame on the composite widget, leaving the child QLineEdit
    without a visible border of its own when focused. Painting the ring inside the
    line edit keeps keyboard focus visible on both widgets (C8 / R41).
    """

    def __init__(self, line_edit, theme_manager) -> None:
        super().__init__(line_edit)
        self.line_edit = line_edit
        self.theme_manager = theme_manager
        line_edit.installEventFilter(self)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(lambda _theme: line_edit.update())

    def eventFilter(self, watched, event) -> bool:
        result = super().eventFilter(watched, event)
        if event.type() == QEvent.Type.FocusIn or event.type() == QEvent.Type.FocusOut:
            watched.update()
        elif event.type() == QEvent.Type.Paint and watched.hasFocus():
            painter = QPainter(watched)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            accent = (
                QColor(self.theme_manager.theme.colors["accent"])
                if self.theme_manager is not None
                else watched.palette().color(watched.palette().ColorRole.Highlight)
            )
            painter.setPen(QPen(accent, THUMB_RING_PX))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            inset = THUMB_RING_PX / 2
            painter.drawRoundedRect(
                QRectF(watched.rect()).adjusted(inset, inset, -inset, -inset),
                THUMB_RING_PX, THUMB_RING_PX,
            )
            painter.end()
        return result


def install_composite_lineedit_ring(line_edit, theme_manager) -> None:
    """Attach a child-owned focus ring painter to a composite widget's line edit."""
    line_edit._padremote_focus_ring = _CompositeLineEditRing(line_edit, theme_manager)
