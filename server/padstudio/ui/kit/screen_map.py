from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ...ui.island.placement import Placement, Rect, Screen, compute_rect
from ..strings import text
from ..metrics import (
    ISLAND_SCREEN_IDENTIFY_MS,
    SCREEN_MAP_EDGE_HIT_SIZE,
    SCREEN_MAP_MAX_WIDTH,
    SCREEN_MAP_MONITOR_GAP,
)


_EDGES = ("top", "right", "bottom", "left")


def _monitor_key(screen: Screen) -> str:
    return str(screen.serial or screen.name)


class _MapCanvas(QWidget):
    placementSelected = Signal(object, str)
    monitorClicked = Signal(str)

    def __init__(self, theme_manager, parent=None, *, monitor_picker: bool = False) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.monitor_picker = monitor_picker
        self.selected_monitor = "all"
        self.screens: list[Screen] = []
        self.placement = Placement(
            "primary", "top", "center", 8, 0, "pill", "medium",
        )
        self.identifying = False
        self._edge_buttons: dict[tuple[int, str], QPushButton] = {}
        self.setMinimumHeight(116)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        self._identify_timer = QTimer(self)
        self._identify_timer.setSingleShot(True)
        self._identify_timer.setInterval(ISLAND_SCREEN_IDENTIFY_MS)
        self._identify_timer.timeout.connect(self._stop_identifying)
        if theme_manager is not None:
            theme_manager.theme_changed.connect(self.update)

    def set_screens(self, screens: list[Screen]) -> None:
        self.screens = list(screens)
        for button in self._edge_buttons.values():
            button.deleteLater()
        self._edge_buttons.clear()
        for index, screen in enumerate(self.screens):
            if self.monitor_picker:
                continue
            for edge in _EDGES:
                button = QPushButton(text(f"island_edge_{edge}_short"), self)
                button.setCheckable(True)
                button.setFixedSize(
                    SCREEN_MAP_EDGE_HIT_SIZE, SCREEN_MAP_EDGE_HIT_SIZE,
                )
                button.setAccessibleName(text(
                    "island_map_edge_name",
                ).format(edge=text(f"island_edge_{edge}"), screen=screen.name))
                button.setAccessibleDescription(text(
                    "island_map_edge_description",
                ).format(edge=text(f"island_edge_{edge}"), screen=screen.name))
                button.clicked.connect(
                    lambda _checked=False, selected=screen, side=edge:
                    self.placementSelected.emit(selected.identity, side)
                )
                self._edge_buttons[(index, edge)] = button
        self._layout_buttons()
        self.updateGeometry()
        self.update()

    def set_placement(self, placement: Placement) -> None:
        self.placement = placement
        self._layout_buttons()
        self.update()

    def set_selected_monitor(self, identity: str) -> None:
        self.selected_monitor = str(identity or "all")
        self.update()

    def mousePressEvent(self, event) -> None:
        if self.monitor_picker and event.button() == Qt.MouseButton.LeftButton:
            point = event.position()
            for screen, rect in zip(self.screens, self._screen_rects()):
                if rect.contains(point):
                    self.monitorClicked.emit(_monitor_key(screen))
                    break
        super().mousePressEvent(event)

    def identify(self) -> None:
        self.identifying = True
        self._identify_timer.start()
        self.update()

    def _stop_identifying(self) -> None:
        self.identifying = False
        self.update()

    def sizeHint(self):
        return QSize(SCREEN_MAP_MAX_WIDTH, 160)

    def minimumSizeHint(self):
        return QSize(240, 116)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_buttons()

    def _screen_rects(self) -> list[QRectF]:
        if not self.screens:
            return []
        world_left = min(screen.geometry.x for screen in self.screens)
        world_top = min(screen.geometry.y for screen in self.screens)
        world_right = max(
            screen.geometry.right for screen in self.screens
        )
        world_bottom = max(
            screen.geometry.bottom for screen in self.screens
        )
        world_width = max(1, world_right - world_left)
        world_height = max(1, world_bottom - world_top)
        margin = SCREEN_MAP_MONITOR_GAP
        factor = min(
            max(1, self.width() - margin * 2) / world_width,
            max(1, self.height() - margin * 2) / world_height,
        )
        canvas_width = world_width * factor
        canvas_height = world_height * factor
        left = (self.width() - canvas_width) / 2
        top = (self.height() - canvas_height) / 2
        return [
            QRectF(
                left + (screen.geometry.x - world_left) * factor,
                top + (screen.geometry.y - world_top) * factor,
                screen.geometry.width * factor,
                screen.geometry.height * factor,
            )
            for screen in self.screens
        ]

    def _layout_buttons(self) -> None:
        for index, (screen, rect) in enumerate(
            zip(self.screens, self._screen_rects())
        ):
            hit = SCREEN_MAP_EDGE_HIT_SIZE
            inset = max(0, round(hit / 3))
            center_x = round(rect.center().x())
            center_y = round(rect.center().y())
            positions = {
                "top": (center_x - hit // 2, round(rect.top()) + inset),
                "right": (round(rect.right()) - hit - inset, center_y - hit // 2),
                "bottom": (center_x - hit // 2, round(rect.bottom()) - hit - inset),
                "left": (round(rect.left()) + inset, center_y - hit // 2),
            }
            for edge, (x, y) in positions.items():
                button = self._edge_buttons.get((index, edge))
                if button is not None:
                    button.setGeometry(x, y, hit, hit)
                    selected_monitor = (
                        self.placement.monitor == "primary" and screen.primary
                    ) or screen.identity == self.placement.monitor
                    button.setChecked(
                        selected_monitor and edge == self.placement.edge,
                    )

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = self.theme_manager.theme
        rects = self._screen_rects()
        for index, (screen, rect) in enumerate(zip(self.screens, rects)):
            fill = QColor(theme.colors["raised"])
            painter.setBrush(fill)
            if self.monitor_picker and (
                self.selected_monitor == "all"
                or self.selected_monitor == _monitor_key(screen)
            ):
                painter.setPen(QColor(theme.colors["accent"]))
            else:
                painter.setPen(QColor(theme.colors["line"]))
            painter.drawRoundedRect(rect, theme.shape.small, theme.shape.small)
            painter.setPen(QColor(theme.colors["muted"]))
            label = str(index + 1) if self.identifying else screen.name
            painter.drawText(
                rect.adjusted(6, 4, -6, -4),
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                label,
            )
        if self.screens and not self.monitor_picker:
            try:
                spot = compute_rect(
                    self.placement, self.screens, (18, 8),
                )
                selected = next(
                    (i for i, screen in enumerate(self.screens)
                     if screen.identity == self.placement.monitor),
                    next(
                        (i for i, screen in enumerate(self.screens)
                         if screen.primary),
                        0,
                    ),
                )
                bounds = self.screens[selected].geometry
                mapped = rects[selected]
                sx = mapped.width() / max(1, bounds.width)
                sy = mapped.height() / max(1, bounds.height)
                marker = QRectF(
                    mapped.left() + (spot.x - bounds.x) * sx,
                    mapped.top() + (spot.y - bounds.y) * sy,
                    max(8, 18 * min(sx, sy)),
                    max(4, 8 * min(sx, sy)),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme.colors["accent"]))
                painter.drawRoundedRect(marker, marker.height() / 2, marker.height() / 2)
            except ValueError:
                pass
        painter.end()


class ScreenMap(QWidget):
    placementSelected = Signal(object, str)
    monitorSelected = Signal(str)

    def __init__(self, theme_manager, parent=None, *, monitor_picker: bool = False) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.monitor_picker = monitor_picker
        self.canvas = _MapCanvas(
            theme_manager, self, monitor_picker=monitor_picker,
        )
        layout.addWidget(self.canvas)
        identify_row = QHBoxLayout()
        identify_row.addStretch(1)
        self.identify_button = QPushButton(text("island_identify_monitors"), self)
        self.identify_button.setAccessibleName(text("island_identify_monitors"))
        self.identify_button.setAccessibleDescription(text("island_identify_monitors"))
        self.identify_button.clicked.connect(self.canvas.identify)
        identify_row.addWidget(self.identify_button)
        layout.addLayout(identify_row)
        self.canvas.placementSelected.connect(self.placementSelected.emit)
        self.canvas.monitorClicked.connect(self._on_monitor_clicked)
        self.setMaximumWidth(SCREEN_MAP_MAX_WIDTH)
        if monitor_picker:
            self.setAccessibleName(text("wallpapers_monitor_title"))
            self.setAccessibleDescription(text("wallpapers_monitor_description"))

    def _on_monitor_clicked(self, identity: str) -> None:
        self.set_selected_monitor(identity)
        self.monitorSelected.emit(identity)

    def set_selected_monitor(self, identity: str) -> None:
        self.canvas.set_selected_monitor(identity)

    def set_screens(self, screens: list[Screen]) -> None:
        self.canvas.set_screens(screens)

    def set_placement(self, placement: Placement) -> None:
        self.canvas.set_placement(placement)
