from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel


class Icon(QLabel):
    _cache: dict[tuple[str, int, str, float], QPixmap] = {}

    def __init__(
        self,
        name: str,
        size: int = 16,
        role: str = "muted",
        parent=None,
        theme_manager=None,
    ) -> None:
        super().__init__(parent)
        self.name = name
        self.role = role
        self.theme_manager = theme_manager
        self._color_override = role if role.startswith("#") else None
        theme_changed = getattr(self.theme_manager, "theme_changed", None)
        if theme_changed is not None:
            theme_changed.connect(self._theme_changed)
        self.setAccessibleName(name)
        self.setAccessibleDescription(f"{name} icon")
        self.setFixedSize(size, size)
        self._render()

    @classmethod
    def _load(
        cls, name: str, size: int, color: str, dpr: float = 1.0,
    ) -> QPixmap | None:
        normalized_color = QColor(color)
        if size <= 0 or dpr <= 0 or not normalized_color.isValid():
            return None
        color_key = normalized_color.name()
        ratio = round(float(dpr), 3)
        key = (name, size, color_key, ratio)
        if key in cls._cache:
            return cls._cache[key]
        path = Path(__file__).resolve().parents[2] / "data" / "icons" / f"{name}.svg"
        if not path.exists():
            return None
        svg = path.read_text(encoding="utf-8").replace(
            "currentColor", color_key,
        )
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if not renderer.isValid():
            return None
        pixel_size = math.ceil(size * ratio)
        pixmap = QPixmap(pixel_size, pixel_size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        renderer.render(painter, QRectF(0, 0, pixel_size, pixel_size))
        painter.end()
        pixmap.setDevicePixelRatio(ratio)
        cls._cache[key] = pixmap
        return pixmap

    def _color(self) -> str:
        if self._color_override is not None:
            return self._color_override
        if self.theme_manager is not None:
            return self.theme_manager.theme.colors[self.role]
        return self.palette().color(QPalette.ColorRole.Text).name()

    def _render(self) -> None:
        pixmap = self._load(
            self.name, self.width(), self._color(), self.devicePixelRatioF(),
        )
        if pixmap is not None:
            self.setPixmap(pixmap)

    def _theme_changed(self, _theme) -> None:
        self._render()

    def set_role(self, role: str) -> None:
        self.role = role
        self._color_override = role if role.startswith("#") else None
        self._render()

    def set_icon(self, name: str) -> None:
        if self.name == name:
            return
        self.name = name
        self.setAccessibleName(name)
        self.setAccessibleDescription(f"{name} icon")
        self._render()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._render()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in {
            QEvent.Type.DevicePixelRatioChange,
            QEvent.Type.ScreenChangeInternal,
        }:
            self._render()


def make_icon(
    name: str,
    size: int,
    normal: str,
    active: str,
    dpr: float | None = None,
) -> QIcon:
    if dpr is None:
        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
        dpr = screen.devicePixelRatio() if screen is not None else 1.0
    icon = QIcon()
    normal_pixmap = Icon._load(name, size, normal, dpr)
    active_pixmap = Icon._load(name, size, active, dpr)
    if normal_pixmap is not None:
        icon.addPixmap(
            normal_pixmap, QIcon.Mode.Normal, QIcon.State.Off,
        )
    if active_pixmap is not None:
        icon.addPixmap(
            active_pixmap, QIcon.Mode.Normal, QIcon.State.On,
        )
    return icon
