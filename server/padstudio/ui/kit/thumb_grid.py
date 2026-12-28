from __future__ import annotations

import queue
import threading
import time
from collections import OrderedDict
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..metrics import (
    COMPACT_GAP, SPACING, THUMB_BADGE_SIZE, THUMB_BUTTON_HEIGHT,
    THUMB_CACHE_PX, THUMB_FRAME_HEIGHT, THUMB_FRAME_WIDTH,
    THUMB_MAX_CACHE_ITEMS, THUMB_RING_PX,
)


class ThumbnailCache:
    """Thread-safe LRU cache of 16:9 thumbnails (256 px wide) as PNG bytes."""

    def __init__(
        self, size: int = THUMB_CACHE_PX, max_items: int = THUMB_MAX_CACHE_ITEMS,
    ) -> None:
        self.size = int(size)
        self.height = max(1, round(self.size * 9 / 16))
        self.max_items = max(1, int(max_items))
        self._entries: OrderedDict[tuple, bytes] = OrderedDict()
        self._lock = threading.Lock()
        self.decode_count = 0

    def key_for(self, path: Path | str) -> tuple:
        path = Path(path)
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = 0
        return (str(path), mtime, self.size, self.height)

    def get(self, path: Path | str) -> bytes | None:
        key = self.key_for(path)
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key]
        data = self.decode(Path(path))
        if data is None:
            return None
        with self._lock:
            self._entries[key] = data
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_items:
                self._entries.popitem(last=False)
        return data

    def decode(self, path: Path) -> bytes | None:
        try:
            from PIL import Image, ImageOps

            with Image.open(path) as image:
                rgb = image.convert("RGB")
                fitted = ImageOps.fit(
                    rgb, (self.size, self.height), Image.Resampling.LANCZOS,
                )
            output = BytesIO()
            fitted.save(output, format="PNG")
            with self._lock:
                self.decode_count += 1
            return output.getvalue()
        except (OSError, ValueError):
            return None


class _ThumbTile(QFrame):
    """16:9 thumbnail surface with selected ring and a current-marker badge."""

    clicked = Signal(str)

    def __init__(self, item_id: str, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.item_id = item_id
        self.theme_manager = theme_manager
        self.selected = False
        self.current = False
        self.pixmap: QPixmap | None = None
        self.setProperty("role", "thumb-tile")
        self.setMinimumSize(THUMB_FRAME_WIDTH // 2, THUMB_FRAME_HEIGHT // 2)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(item_id)
        theme_manager.theme_changed.connect(self.update)

    def set_pixmap(self, data: bytes) -> None:
        pixmap = QPixmap()
        if pixmap.loadFromData(data, "PNG"):
            self.pixmap = pixmap
            self.update()

    def heightForWidth(self, width: int) -> int:
        return max(1, round(width * 9 / 16))

    def hasHeightForWidth(self) -> bool:
        return True

    def sizeHint(self) -> QSize:
        return QSize(THUMB_FRAME_WIDTH, THUMB_FRAME_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(THUMB_FRAME_WIDTH // 2, THUMB_FRAME_HEIGHT // 2)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.item_id)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        del event
        theme = self.theme_manager.theme
        colors = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = theme.shape.small
        inner = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setBrush(QColor(colors["inset"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(inner, radius, radius)
        if self.pixmap is not None and not self.pixmap.isNull():
            target = inner
            scaled = self.pixmap.size().scaled(
                target.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio,
            )
            source_x = (target.width() - scaled.width()) / 2
            source_y = (target.height() - scaled.height()) / 2
            dest = QRectF(
                target.left() + source_x, target.top() + source_y,
                scaled.width(), scaled.height(),
            )
            painter.save()
            painter.setClipRect(target)
            painter.drawPixmap(dest, self.pixmap, QRectF(self.pixmap.rect()))
            painter.restore()
        ring_width = THUMB_RING_PX if self.selected else 1
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(
            QColor(colors["accent"] if self.selected else colors["line"]),
            ring_width,
        ))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(1, 1, -1, -1),
            radius + 1, radius + 1,
        )
        if self.current:
            badge = QRectF(
                inner.left() + SPACING[0], inner.top() + SPACING[0],
                THUMB_BADGE_SIZE, THUMB_BADGE_SIZE,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["accent"]))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QPen(QColor(colors["on_accent"]), 2))
            painter.drawLine(
                QPointF(badge.left() + 4, badge.center().y()),
                QPointF(badge.center().x() - 1, badge.bottom() - 4),
            )
            painter.drawLine(
                QPointF(badge.center().x() - 1, badge.bottom() - 4),
                QPointF(badge.right() - 3, badge.top() + 4),
            )
        painter.end()


class ThumbGrid(QWidget):
    """Grid of 16:9 lazy-loaded thumbnails cached at 256 px on a worker thread."""

    selected = Signal(str)

    def __init__(
        self, theme_manager, parent=None, *, columns: int = 3, start_worker: bool = True,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.columns = max(1, columns)
        self.cache = ThumbnailCache()
        self._items: list = []
        self._cells: dict[str, tuple[QFrame, _ThumbTile, QPushButton, object]] = {}
        self._pending: dict[str, tuple] = {}
        self._queue: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        self._done = threading.Event()
        self._stop = False
        self._sync_mode = not start_worker
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.selected_id = ""
        self.current_id = ""
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(COMPACT_GAP)
        from ..strings import text
        self.setAccessibleName(text("wallpapers_thumb_grid"))
        # Results are drained on the GUI thread with a timer. The decode worker
        # never touches Qt objects, so it cannot emit into a destroyed widget.
        self._poll = QTimer(self)
        self._poll.setInterval(10)
        self._poll.timeout.connect(self._drain_results)
        self._worker: threading.Thread | None = None
        if start_worker:
            self._worker = threading.Thread(
                target=_thumbnail_worker,
                args=(self.cache, self._queue, self._results, self._done),
                name="padstudio-thumb-cache", daemon=True,
            )
            self._worker.start()

    def shutdown(self) -> None:
        if self._stop:
            return
        self._stop = True
        self._done.set()
        self._pending.clear()
        self._poll.stop()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        while True:
            try:
                self._results.get_nowait()
            except queue.Empty:
                break
        self._queue.put(None)
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=0.5)

    @staticmethod
    def _field(item, name: str, default=""):
        if isinstance(item, dict):
            return item.get(name, default)
        return getattr(item, name, default)

    def set_items(self, items: list) -> None:
        self._items = list(items)
        self._pending.clear()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        while True:
            try:
                self._results.get_nowait()
            except queue.Empty:
                break
        while self._grid.count():
            child = self._grid.takeAt(0).widget()
            if child is not None:
                child.hide()
                child.setParent(None)
                child.deleteLater()
        self._cells.clear()
        for index, item in enumerate(self._items):
            item_id = str(self._field(item, "id"))
            name = str(self._field(item, "name"))
            path = Path(self._field(item, "path"))
            container = QFrame(self)
            container.setProperty("role", "background")
            cell_layout = QVBoxLayout(container)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            cell_layout.setSpacing(SPACING[0])
            tile = _ThumbTile(item_id, self.theme_manager, container)
            tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            tile.setAccessibleName(name)
            button = QPushButton(name, container)
            button.setObjectName(f"thumb-select-{item_id}")
            button.setMinimumHeight(THUMB_BUTTON_HEIGHT)
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setAccessibleDescription(name)
            current_label = self._make_current_label(container)
            cell_layout.addWidget(tile)
            cell_layout.addWidget(button)
            cell_layout.addWidget(current_label, 0, Qt.AlignmentFlag.AlignHCenter)
            cell_layout.addStretch(1)
            tile.clicked.connect(self.select)
            button.clicked.connect(self.select)
            row, col = divmod(index, self.columns)
            self._grid.addWidget(container, row, col)
            self._cells[item_id] = (container, tile, button, current_label)
        self._sync_marks()
        self._sync_tile_heights()
        self.updateGeometry()
        self.load_visible()

    def _sync_tile_heights(self) -> None:
        if not self._cells:
            return
        spacing = max(0, self._grid.spacing())
        cell_width = max(
            1, (max(1, self.width()) - spacing * (self.columns - 1)) // self.columns,
        )
        tile_height = max(1, round(cell_width * 9 / 16))
        for _, tile, _, _ in self._cells.values():
            if tile.height() != tile_height:
                tile.setFixedHeight(tile_height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_tile_heights()

    def _make_current_label(self, parent):
        from PySide6.QtWidgets import QLabel
        from ..strings import text
        label = QLabel(text("wallpapers_current_badge"), parent)
        label.setProperty("role", "muted")
        label.setAccessibleName(text("wallpapers_current_badge"))
        return label

    def _key_for_item(self, item_id: str):
        for item in self._items:
            if str(self._field(item, "id")) == item_id:
                return self.cache.key_for(Path(self._field(item, "path")))
        return None

    def select(self, item_id: str) -> None:
        if item_id not in self._cells:
            return
        self.selected_id = item_id
        self._sync_marks()
        self.selected.emit(item_id)

    def set_current(self, current_id: str) -> None:
        self.current_id = str(current_id or "")
        self._sync_marks()

    def set_selected(self, item_id: str) -> None:
        self.selected_id = str(item_id or "")
        self._sync_marks()

    def _sync_marks(self) -> None:
        for item_id, (_, tile, button, current_label) in self._cells.items():
            selected = item_id == self.selected_id
            current = bool(self.current_id) and item_id == self.current_id
            tile.selected = selected
            tile.current = current
            button.setProperty("active", "true" if selected else "false")
            button.style().unpolish(button)
            button.style().polish(button)
            current_label.setVisible(current)
            tile.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.load_visible()

    def load_visible(self) -> None:
        if self._stop:
            return
        for item_id, (container, tile, _, _) in self._cells.items():
            if tile.pixmap is not None or not container.isVisible():
                continue
            item = next(
                (it for it in self._items if str(self._field(it, "id")) == item_id),
                None,
            )
            if item is None:
                continue
            path = Path(self._field(item, "path"))
            if self._sync_mode:
                data = self.cache.get(path)
                if data is not None:
                    tile.set_pixmap(data)
                continue
            key = self.cache.key_for(path)
            if self._pending.get(item_id) == key:
                continue
            self._pending[item_id] = key
            self._queue.put((item_id, path, key))
        if self._pending and not self._sync_mode:
            self._poll.start()

    def _drain_results(self) -> None:
        while True:
            try:
                item_id, key, data = self._results.get_nowait()
            except queue.Empty:
                break
            self._deliver(item_id, key, data)
        if not self._pending:
            self._poll.stop()

    def _deliver(self, item_id: str, key: object, data: bytes) -> None:
        if self._stop or self._pending.get(item_id) != key:
            return  # Stale result from before an item list reload.
        self._pending.pop(item_id, None)
        cell = self._cells.get(item_id)
        if cell is not None:
            try:
                cell[1].set_pixmap(data)
            except RuntimeError:
                pass
        if not self._pending:
            self._poll.stop()

    def pending_count(self) -> int:
        return len(self._pending)

    def wait_for_thumbnails(self, app=None, timeout_ms: int = 3000) -> bool:
        from PySide6.QtWidgets import QApplication

        app = app or QApplication.instance()
        if app is None or self._sync_mode:
            return not self._pending
        deadline = time.monotonic() + max(0.05, timeout_ms / 1000)
        while self._pending and time.monotonic() < deadline:
            app.processEvents()
            self._drain_results()
            self.load_visible()
            time.sleep(0.01)
        app.processEvents()
        self._drain_results()
        return not self._pending


def _thumbnail_worker(cache: ThumbnailCache, tasks, results, done) -> None:
    """Decode queued thumbnails off the GUI thread; never touches Qt widgets."""
    while not done.is_set():
        task = tasks.get()
        if task is None or done.is_set():
            return
        item_id, path, key = task
        try:
            data = cache.get(path)
        except Exception:
            data = None
        if data is not None and not done.is_set():
            results.put((item_id, key, data))
