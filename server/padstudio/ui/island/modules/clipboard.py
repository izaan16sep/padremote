from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ....core.clipboard import ClipboardHistory
from ....winapi.clipboard import write_text
from ...kit.empty_state import EmptyState
from ...metrics import (
    ISLAND_CLIPBOARD_MAX_ITEMS,
    ISLAND_CLIPBOARD_PREVIEW_CHARS,
    ISLAND_HIT,
    ISLAND_PAGE_HEIGHTS,
)
from ...services.models import Snapshot
from ...strings import text


class ClipboardModule(QWidget):
    """Opt-in memory-only clipboard history (M33.6, R25, R43)."""

    enable_requested = Signal(bool)

    def __init__(
        self,
        parent=None,
        *,
        writer=None,
        enabled: bool = False,
    ) -> None:
        super().__init__(parent)
        self._writer = writer or write_text
        self.history = ClipboardHistory(
            enabled=False,
            max_items=ISLAND_CLIPBOARD_MAX_ITEMS,
            preview_chars=ISLAND_CLIPBOARD_PREVIEW_CHARS,
        )
        self.off_state = EmptyState(
            text("island_clipboard_off_title"),
            text("island_clipboard_off_description"),
            self,
        )
        self.turn_on_button = QPushButton(text("island_clipboard_turn_on"))
        self.turn_on_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.turn_on_button.setAccessibleName(self.turn_on_button.text())
        self.turn_on_button.clicked.connect(
            lambda: self.enable_requested.emit(True)
        )
        self.off_state.layout().addWidget(self.turn_on_button)

        self.empty_state = EmptyState(
            text("island_clipboard_empty_title"),
            text("island_clipboard_empty_description"),
            self,
        )
        self.items = QListWidget(self)
        self.items.setAccessibleName(text("island_module_clipboard"))
        self.items.setAccessibleDescription(
            text("island_module_clipboard_description")
        )
        self.items.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.items.itemClicked.connect(self._copy_item)
        self.items.itemActivated.connect(self._copy_item)

        self.clear_button = QPushButton(text("island_clipboard_clear_all"))
        self.clear_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.clear_button.setAccessibleName(self.clear_button.text())
        self.clear_button.clicked.connect(self.clear)
        self.turn_off_button = QPushButton(text("island_clipboard_turn_off"))
        self.turn_off_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.turn_off_button.setAccessibleName(self.turn_off_button.text())
        self.turn_off_button.clicked.connect(
            lambda: self.enable_requested.emit(False)
        )
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addWidget(self.clear_button)
        actions.addStretch(1)
        actions.addWidget(self.turn_off_button)

        self.content = QWidget(self)
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(4)
        content_layout.addWidget(self.empty_state, 1)
        content_layout.addWidget(self.items, 1)
        content_layout.addLayout(actions)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.off_state)
        layout.addWidget(self.content)
        self._row_widgets: list[QWidget] = []
        self._render()
        if enabled:
            self.set_enabled(True)

    @property
    def enabled(self) -> bool:
        return bool(self.history.enabled)

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["clipboard"]

    def glance(self) -> tuple[str, int, str]:
        return text("island_module_clipboard"), 0, text("island_clipboard_icon")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.history.enabled = enabled
        if not enabled:
            self.history.clear()
        self._render()

    def add_text(self, value: object, *, excluded: bool = False) -> bool:
        previous = list(self.history.items)
        added = self.history.add(value, excluded=excluded)
        if self.history.items != previous:
            self._render()
        return added

    def clear(self) -> None:
        self.history.clear()
        self._render()

    def toggle_pin(self, value: str) -> bool:
        if self.history.is_pinned(value):
            changed = self.history.unpin(value)
        else:
            changed = self.history.pin(value)
        if changed:
            self._render()
        return changed

    def copy_item(self, value: object) -> bool:
        if not isinstance(value, str) or not value:
            return False
        try:
            return bool(self._writer(value))
        except Exception:
            return False

    def stop(self) -> None:
        return None

    def _copy_item(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        value = item.data(Qt.ItemDataRole.UserRole)
        self.copy_item(value)

    def _render(self) -> None:
        enabled = self.enabled
        self.off_state.setVisible(not enabled)
        self.content.setVisible(enabled)
        if not enabled:
            return
        self.items.clear()
        self._row_widgets.clear()
        for value in self.history.items:
            preview = self.history.preview(value)
            item = QListWidgetItem(preview)
            item.setData(Qt.ItemDataRole.UserRole, value)
            item.setToolTip(preview)
            self.items.addItem(item)
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(4, 0, 4, 0)
            row_layout.setSpacing(4)
            label = QLabel(preview, row)
            label.setAccessibleName(preview)
            label.setAccessibleDescription(text("island_clipboard_preview"))
            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
            )
            row_layout.addWidget(label, 1)
            pinned = self.history.is_pinned(value)
            pin_button = QPushButton(
                text(
                    "island_clipboard_unpin"
                    if pinned else "island_clipboard_pin"
                ),
                row,
            )
            pin_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
            pin_button.setAccessibleName(
                text("island_clipboard_unpin" if pinned else "island_clipboard_pin")
            )
            pin_button.clicked.connect(
                lambda checked=False, selected=value:
                self.toggle_pin(selected)
            )
            row_layout.addWidget(pin_button)
            self.items.setItemWidget(item, row)
            self._row_widgets.append(row)
        has_items = bool(self.history.items)
        self.items.setVisible(has_items)
        self.empty_state.setVisible(not has_items)
        self.clear_button.setEnabled(has_items)
