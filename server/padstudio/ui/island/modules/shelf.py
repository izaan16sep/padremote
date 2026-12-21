from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ....core.shelf import icon_for_path
from ...kit.empty_state import EmptyState
from ...kit.icon import Icon
from ...metrics import ISLAND_HIT, ISLAND_PAGE_HEIGHTS
from ...services.models import Snapshot
from ...strings import text


def _metadata_for_strings(paths: list[str]) -> list[dict[str, object]]:
    """Build display metadata without touching the disk (UI thread safe)."""
    items: list[dict[str, object]] = []
    for raw in paths:
        if not isinstance(raw, str) or not raw:
            continue
        path = Path(raw)
        items.append({
            "path": raw,
            "name": path.name or raw,
            "icon": icon_for_path(path, is_dir=False),
            "missing": False,
            "is_dir": False,
        })
    return items


class _ShelfRow(QWidget):
    def __init__(self, item: dict[str, object], module: "ShelfModule") -> None:
        super().__init__(module.rows_widget)
        self.item = item
        self.module = module
        self.path = str(item.get("path") or "")
        self.missing = bool(item.get("missing"))
        self._start: QPoint | None = None
        self.setProperty("role", "shelf-row")
        self.setAccessibleName(str(item.get("name") or self.path))
        if self.missing:
            self.setProperty("missing", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(6)
        self.icon = Icon(
            str(item.get("icon") or "app-window"),
            16,
            "muted",
            self,
            module.theme_manager,
        )
        layout.addWidget(self.icon)
        name = str(item.get("name") or self.path)
        self.open_button = QPushButton(name, self)
        self.open_button.setFlat(True)
        self.open_button.setMinimumHeight(ISLAND_HIT)
        self.open_button.setAccessibleName(
            text("island_shelf_open_item").format(name=name)
        )
        self.open_button.setToolTip(self.path)
        if self.missing:
            self.open_button.setEnabled(False)
        self.open_button.clicked.connect(
            lambda checked=False, selected=self.path:
            module.open_requested.emit(selected)
        )
        layout.addWidget(self.open_button, 1)
        if self.missing:
            self.missing_label = QLabel(text("island_shelf_missing"), self)
            self.missing_label.setProperty("role", "muted")
            self.missing_label.setAccessibleName(text("island_shelf_missing"))
            layout.addWidget(self.missing_label)
        else:
            self.missing_label = None
        self.remove_button = QPushButton("X", self)
        self.remove_button.setFixedSize(ISLAND_HIT, ISLAND_HIT)
        self.remove_button.setAccessibleName(
            text("island_shelf_remove_item").format(name=name)
        )
        self.remove_button.clicked.connect(
            lambda checked=False, selected=self.path:
            module.remove_requested.emit(selected)
        )
        layout.addWidget(self.remove_button)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._start is None
            or not event.buttons() & Qt.MouseButton.LeftButton
            or (event.position().toPoint() - self._start).manhattanLength()
            < self.startDragDistance()
            or self.missing
        ):
            super().mouseMoveEvent(event)
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(self.path)])
        drag.setMimeData(mime)
        drag.exec(
            Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
            Qt.DropAction.CopyAction,
        )
        self._start = None
        event.accept()


class ShelfModule(QWidget):
    """Path-only file shelf fed by dropping files on the Island (M33.6)."""

    accepts_drop = True
    add_requested = Signal(str)
    remove_requested = Signal(str)
    open_requested = Signal(str)
    refresh_requested = Signal()

    def __init__(self, parent=None, *, theme_manager=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.items_data: list[dict[str, object]] = []
        self.paths: list[str] = []
        self.rows: list[_ShelfRow] = []
        self.empty_state = EmptyState(
            text("island_shelf_empty_title"),
            text("island_shelf_empty_description"),
            self,
        )
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.rows_widget = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(2)
        self.rows_layout.addStretch(1)
        self.scroll.setWidget(self.rows_widget)
        self.status = QLabel(self)
        self.status.setAccessibleName(text("island_shelf_status"))
        self.status.setProperty("role", "muted")
        self.status.setVisible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.empty_state, 1)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(self.status)
        self.setAcceptDrops(True)
        self._render()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["shelf"]

    def glance(self) -> tuple[str, int, str]:
        return text("island_module_shelf"), 0, text("island_shelf_icon")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_requested.emit()

    def set_paths(self, paths: object) -> None:
        if isinstance(paths, list):
            strings = [path for path in paths if isinstance(path, str)]
        else:
            strings = []
        self.set_metadata(_metadata_for_strings(strings))

    def set_metadata(self, items: object) -> None:
        metadata: list[dict[str, object]] = []
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("path"), str):
                    metadata.append(dict(item))
                elif isinstance(item, str) and item:
                    metadata.extend(_metadata_for_strings([item]))
        self.items_data = metadata
        self.paths = [str(item["path"]) for item in metadata]
        self._render()

    def show_error(self, message: str) -> None:
        self.status.setText(
            text("island_shelf_operation_failed").format(message=message)
        )
        self.status.setVisible(True)

    def stop(self) -> None:
        return None

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        for url in event.mimeData().urls():
            if url.isLocalFile():
                local = url.toLocalFile()
                if local:
                    self.add_requested.emit(local)
        event.acceptProposedAction()

    def _render(self) -> None:
        for row in self.rows:
            row.setParent(None)
            row.deleteLater()
        self.rows.clear()
        while self.rows_layout.count() > 1:
            child = self.rows_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.setParent(None)
        for item in self.items_data:
            row = _ShelfRow(item, self)
            self.rows.append(row)
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, row)
        has_items = bool(self.items_data)
        self.scroll.setVisible(has_items)
        self.empty_state.setVisible(not has_items)
