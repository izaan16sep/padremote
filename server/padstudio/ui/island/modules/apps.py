from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...kit.empty_state import EmptyState
from ...kit.icon import Icon
from ...metrics import ISLAND_APPS_VISIBLE_LIMIT, ISLAND_HIT, ISLAND_PAGE_HEIGHTS
from ...services.models import Snapshot
from ...strings import text


class AppsModule(QWidget):
    """Up to eight Start Menu entries as glyph plus name (M33.5)."""

    refresh_requested = Signal()
    launch_requested = Signal(str)
    open_studio_requested = Signal()

    def __init__(
        self,
        parent=None,
        *,
        theme_manager=None,
        launch=None,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.launch = launch
        self.targets: dict[str, str] = {}
        self._loaded = False
        self._loading = False
        self.tiles: list[QPushButton] = []
        self.empty_state = EmptyState(
            text("island_apps_empty_title"),
            text("island_apps_empty_description"),
            self,
        )
        self.open_studio_button = QPushButton(
            text("island_open_studio"), self.empty_state,
        )
        self.open_studio_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.open_studio_button.setAccessibleName(
            self.open_studio_button.text()
        )
        self.open_studio_button.clicked.connect(
            self.open_studio_requested.emit
        )
        self.empty_state.layout().addWidget(self.open_studio_button)
        self.error_label = QLabel()
        self.error_label.setAccessibleName(text("island_apps_status"))
        self.error_label.setWordWrap(True)
        self.error_label.setProperty("role", "muted")
        self.error_label.setVisible(False)
        self.status = QWidget(self)
        status_layout = QVBoxLayout(self.status)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.addWidget(self.empty_state)
        status_layout.addWidget(self.error_label)
        self.tiles_widget = QWidget(self)
        self.tiles_layout = QGridLayout(self.tiles_widget)
        self.tiles_layout.setContentsMargins(0, 0, 0, 0)
        self.tiles_layout.setSpacing(8)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.status)
        layout.addWidget(self.tiles_widget, 1)
        self._render()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["apps"]

    def glance(self) -> tuple[str, int, str]:
        return text("island_module_apps"), 0, text("island_apps_icon")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def set_targets(self, targets: object) -> None:
        self._loading = False
        self._loaded = True
        entries: dict[str, str] = {}
        items = (
            targets.items() if isinstance(targets, dict)
            else targets if isinstance(targets, (list, tuple))
            else ()
        )
        for item in items:
            if isinstance(targets, dict):
                name, target = item
            elif isinstance(item, dict):
                name = item.get("name")
                target = item.get("target") or item.get("path")
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                name, target = item[0], item[1]
            else:
                continue
            if (
                isinstance(name, str) and name and isinstance(target, str)
                and target
            ):
                entries[name] = target
            if len(entries) >= ISLAND_APPS_VISIBLE_LIMIT:
                break
        self.targets = entries
        self._render()

    def show_error(self, message: str) -> None:
        self._loading = False
        self.error_label.setText(
            text("island_apps_launch_failed").format(message=message)
            if message else text("island_apps_load_failed")
        )
        self.error_label.setVisible(True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._loaded and not self._loading:
            self._loading = True
            self.refresh_requested.emit()

    def _render(self) -> None:
        names = list(self.targets)[:ISLAND_APPS_VISIBLE_LIMIT]
        while len(self.tiles) < len(names):
            button = QPushButton(self.tiles_widget)
            button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
            )
            button.setIconSize(QSize(16, 16))
            button.clicked.connect(
                lambda checked=False, tile=button: self._launch(tile)
            )
            self.tiles.append(button)
            self.tiles_layout.addWidget(
                button, (len(self.tiles) - 1) // 4, (len(self.tiles) - 1) % 4,
            )
        for button, name in zip(self.tiles, names):
            button.setText(name)
            button.setProperty("app_name", name)
            button.setAccessibleName(name)
            button.setAccessibleDescription(
                text("island_apps_tile").format(name=name)
            )
            button.setToolTip(name)
            button.setIcon(self._app_icon())
            button.setVisible(True)
        for button in self.tiles[len(names):]:
            button.setVisible(False)
        self.tiles_widget.setVisible(bool(names))
        self.empty_state.setVisible(not names)
        if names:
            self.error_label.setVisible(False)
        self.status.setVisible(not names or self.error_label.isVisible())

    def _launch(self, button: QPushButton) -> None:
        name = button.property("app_name")
        target = self.targets.get(name) if isinstance(name, str) else None
        if not target:
            return
        if callable(self.launch):
            self.launch(target)
        else:
            self.launch_requested.emit(target)

    def _app_icon(self) -> QIcon:
        color = None
        manager = self.theme_manager
        if manager is not None:
            try:
                color = manager.theme.colors["on_island"]
            except Exception:
                color = None
        if not color:
            color = self.palette().color(self.foregroundRole()).name()
        pixmap = Icon._load("app-window", 16, color, self.devicePixelRatioF())
        return QIcon(pixmap) if pixmap is not None else QIcon()
