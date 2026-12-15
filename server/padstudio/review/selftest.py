from __future__ import annotations

from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from .checks import rounded_interior_is_opaque, window_matches_shape


def run_selftest() -> bool:
    app = QApplication.instance() or QApplication([])
    translucent = QImage(100, 60, QImage.Format.Format_ARGB32)
    translucent.fill(QColor(0, 0, 0, 0))
    painter = QPainter(translucent)
    path = QPainterPath()
    path.addRoundedRect(translucent.rect(), 12, 12)
    painter.fillPath(path, QColor(10, 10, 10, 80))
    painter.end()
    if rounded_interior_is_opaque(translucent, 12):
        return False

    oversized = QWidget()
    oversized.setFixedSize(110, 60)
    rendered = QImage(100, 60, QImage.Format.Format_ARGB32)
    rendered.fill(QColor(0, 0, 0, 0))
    painter = QPainter(rendered)
    path = QPainterPath()
    path.addRoundedRect(rendered.rect(), 12, 12)
    painter.fillPath(path, QColor(10, 10, 10, 255))
    painter.end()
    rejected = not window_matches_shape(oversized, rendered)
    oversized.close()
    app.processEvents()
    return rejected
