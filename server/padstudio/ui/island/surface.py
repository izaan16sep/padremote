from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget

from .paint import paint_island_shell, shell_rect
from .styles import IslandStyleSpec, shape_for, style_for


class IslandSurface(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self._corner_radius = None
        self._style_id = "float"
        self._shape_override = "auto"
        self._edge = "top"
        self._backdrop: QImage | None = None
        self._surface_mode = "glass"
        self.spec: IslandStyleSpec = style_for("float")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.theme_manager.theme_changed.connect(self.update)

    @property
    def style_id(self) -> str:
        return self._style_id

    def set_style(self, style_id: object) -> None:
        self._style_id = style_for(style_id).id
        self.spec = style_for(style_id)
        self.update()

    def set_backdrop(self, image: QImage | None, surface_mode: str) -> None:
        self._backdrop = image
        self._surface_mode = (
            surface_mode if surface_mode in {"solid", "glass", "backdrop"}
            else "glass"
        )
        self.update()

    @property
    def corner_radius(self) -> float:
        return (
            self.theme_manager.theme.shape.island
            if self._corner_radius is None
            else self._corner_radius
        )

    def set_corner_radius(self, radius: float) -> None:
        self._corner_radius = max(0.0, radius)
        self.update()

    def set_shape(self, shape_override: object, edge: str) -> None:
        self._shape_override = (
            shape_override
            if isinstance(shape_override, str)
            and shape_override in {"auto", "pill", "rounded", "notch"}
            else "auto"
        )
        self._edge = edge if edge in {"top", "right", "bottom", "left"} else "top"
        self.update()

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        rect = shell_rect(
            QRectF(self.rect()), self.spec, self._shape_override,
        )
        radius = self.corner_radius
        if self.spec.shadow:
            radius = max(0.0, radius - 3.0)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        has_backdrop = (
            self._surface_mode == "backdrop"
            and self._backdrop is not None
            and not self._backdrop.isNull()
            and shape_for(self.spec, self._shape_override) != "bare"
        )
        if has_backdrop:
            from .paint import style_path

            path = style_path(
                rect, self.spec, radius,
                shape_override=self._shape_override,
                edge=self._edge,
            )
            painter.save()
            painter.setClipPath(path)
            painter.drawImage(self.rect(), self._backdrop)
            painter.restore()
        paint_island_shell(
            painter, rect, theme, self.spec, radius,
            opacity=(
                1.0 if self._surface_mode == "solid"
                else None
            ),
            shape_override=self._shape_override,
            edge=self._edge,
            paint_fill=not has_backdrop,
        )
        painter.end()
