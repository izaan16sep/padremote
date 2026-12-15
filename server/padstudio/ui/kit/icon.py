from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel

from ..metrics import STUDIO_HIT


class Icon(QLabel):
    _cache: dict[tuple[str, int, str], QPixmap] = {}

    def __init__(self, name: str, size: int = 16, role: str = "#e8eaf0", parent=None) -> None:
        super().__init__(parent)
        self.name = name
        self.setAccessibleName(name)
        self.setAccessibleDescription(f"{name} icon")
        self.setFixedSize(size, size)
        pixmap = self._load(name, size, role)
        if pixmap is not None:
            self.setPixmap(pixmap)

    @classmethod
    def _load(cls, name: str, size: int, role: str) -> QPixmap | None:
        key = (name, size, role)
        if key in cls._cache:
            return cls._cache[key]
        path = Path(__file__).resolve().parents[2] / "data" / "icons" / f"{name}.svg"
        if not path.exists():
            return None
        renderer = QSvgRenderer(str(path))
        if not renderer.isValid():
            return None
        from PySide6.QtGui import QPainter
        from PySide6.QtCore import QRect
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        renderer.render(painter, QRect(0, 0, size, size))
        painter.end()
        cls._cache[key] = pixmap
        return pixmap
