from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from ..kit.page_header import PageHeader
from ..kit.pill import Pill
from ..metrics import CONTENT_PADDING, PAGE_GAP
from ..services.models import Snapshot
from ..focus import set_visual_tab_order
from ..strings import text
from .pages import create_page_specs
from .router import Router
from .sidebar import Sidebar


class StudioShell(QWidget):
    def __init__(
        self, settings, hub, theme_manager, page_factories: dict,
        initial_page: str | None = None, parent=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.hub = hub
        self.theme_manager = theme_manager
        self.specs = create_page_specs(page_factories)
        self.setProperty("role", "background")
        self.sidebar = Sidebar(self.specs, theme_manager, self)
        reduced_motion = settings.get("ui_reduce_motion") == "on"
        self.router = Router(self.specs, reduced_motion, self)
        self.page_header = PageHeader("", "")
        self.page_title, self.page_subtitle = self.page_header.labels
        self.connection_pill = Pill()
        self.connection_pill.setAccessibleDescription(
            text("connection_status_description")
        )
        header = QWidget()
        header_layout = QHBoxLayout(header)
        self.header_layout = header_layout
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(self.page_header, 1)
        self.island_header = QWidget(header)
        self.island_header_layout = QHBoxLayout(self.island_header)
        self.island_header_layout.setContentsMargins(0, 0, 0, 0)
        self.island_header_layout.setSpacing(8)
        self.island_header.hide()
        self.header_pills = QWidget(header)
        header_pills_layout = QHBoxLayout(self.header_pills)
        header_pills_layout.setContentsMargins(0, 0, 0, 0)
        header_pills_layout.setSpacing(8)
        header_pills_layout.addWidget(self.island_header)
        header_pills_layout.addWidget(
            self.connection_pill, 0, Qt.AlignmentFlag.AlignTop,
        )
        header_layout.addWidget(self.header_pills)

        content = QWidget()
        content.setProperty("role", "background")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(
            CONTENT_PADDING, CONTENT_PADDING,
            CONTENT_PADDING, CONTENT_PADDING,
        )
        content_layout.setSpacing(PAGE_GAP)
        content_layout.addWidget(header)
        content_layout.addWidget(self.router, 1)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)

        self.sidebar.page_selected.connect(self.router.navigate)
        self.router.page_changed.connect(self._page_changed)
        self.hub.snapshot_changed.connect(self._snapshot_changed)
        self.theme_manager.theme_changed.connect(
            self._schedule_visual_tab_order
        )
        QApplication.instance().fontChanged.connect(
            self._schedule_visual_tab_order
        )
        self._shortcuts: list[QShortcut] = []
        for index, spec in enumerate(self.specs, 1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(
                lambda page_id=spec.id: self.router.navigate(page_id)
            )
            self._shortcuts.append(shortcut)
        back = QShortcut(QKeySequence("Alt+Left"), self)
        back.setContext(Qt.ShortcutContext.WindowShortcut)
        back.activated.connect(self.router.go_back)
        self._shortcuts.append(back)

        stored_page = settings.get("studio_last_page")
        chosen = initial_page or (
            stored_page if stored_page in self.router.page_ids else "home"
        )
        self.router.preload("island")
        island_page = self.router.page("island")
        self.island_header_layout.addWidget(island_page.status_pill)
        self.island_header_layout.addWidget(island_page.visible_toggle)
        self.router.preload("looks")
        self.router.preload("settings")
        self.router.navigate(chosen)
        self._snapshot_changed(self.hub.snapshot)
        self._update_header_layout()

    def navigate(self, page_id: str) -> QWidget:
        return self.router.navigate(page_id)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_header_layout()
        self._schedule_visual_tab_order()

    def _update_header_layout(self) -> None:
        direction = (
            QBoxLayout.Direction.TopToBottom
            if self.width() <= 900
            else QBoxLayout.Direction.LeftToRight
        )
        if self.header_layout.direction() != direction:
            self.header_layout.setDirection(direction)

    def _page_changed(self, page_id: str, page: QWidget) -> None:
        spec = self.router.specs[page_id]
        self.page_header.set_text(
            text(spec.title_key),
            "" if page_id == "island" else text(spec.subtitle_key),
        )
        self.sidebar.set_active(page_id)
        self.island_header.setVisible(page_id == "island")
        self.settings.set("studio_last_page", page_id)
        update = getattr(page, "update_snapshot", None)
        if callable(update):
            update(self.hub.snapshot)
        QTimer.singleShot(0, self._set_visual_tab_order)

    def _schedule_visual_tab_order(self, *_args) -> None:
        QTimer.singleShot(0, self._relayout_for_tab_order)

    def _relayout_for_tab_order(self) -> None:
        window = self.window()
        for widget in (window, *window.findChildren(QWidget)):
            layout = widget.layout()
            if layout is not None:
                layout.activate()
        QTimer.singleShot(0, self._set_visual_tab_order)

    def _set_visual_tab_order(self) -> None:
        set_visual_tab_order(self.window())

    def _snapshot_changed(self, snapshot: Snapshot) -> None:
        if not snapshot.phone.available:
            status_key = "server_unavailable"
            status = "unavailable"
        elif snapshot.phone.connected:
            status_key = "phone_connected"
            status = "connected"
        else:
            status_key = "phone_waiting"
            status = "waiting"
        self.connection_pill.setText(text(status_key))
        self.connection_pill.setAccessibleName(text(status_key))
        self.connection_pill.set_status(status)
        for page_id in ("home", "phone"):
            page = self.router.page(page_id)
            update = getattr(page, "update_snapshot", None)
            if callable(update):
                update(snapshot)

    def closeEvent(self, event) -> None:
        self.router.hide_current()
        super().closeEvent(event)
