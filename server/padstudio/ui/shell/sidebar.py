from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from ..kit.icon import Icon
from ..kit.nav_item import NavItem
from ..metrics import (
    ICON_SIZE, SIDEBAR_GAP, SIDEBAR_PADDING, SIDEBAR_WIDTH,
)
from ..strings import text
from .pages import PageSpec


class Sidebar(QWidget):
    page_selected = Signal(str)

    def __init__(self, specs: tuple[PageSpec, ...], theme_manager, parent=None):
        super().__init__(parent)
        self.setProperty("role", "sidebar")
        self.setMinimumWidth(SIDEBAR_WIDTH)
        self.setMaximumWidth(SIDEBAR_WIDTH)
        self.setAccessibleName(text("sidebar_name"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            SIDEBAR_PADDING, SIDEBAR_PADDING,
            SIDEBAR_PADDING, SIDEBAR_PADDING,
        )
        layout.setSpacing(SIDEBAR_GAP)
        self._theme_manager = theme_manager
        self._buttons: dict[str, NavItem] = {}
        self._icons: dict[str, Icon] = {}
        title = QLabel(text("app_title"))
        title.setAccessibleName(text("app_title"))
        layout.addWidget(title)
        self._main_layout = layout
        self._settings_spec = next(
            (spec for spec in specs if spec.pinned_bottom), None,
        )
        for spec in specs:
            if spec.pinned_bottom:
                continue
            self._add_item(spec)
        layout.addStretch(1)
        if self._settings_spec is not None:
            self._add_item(self._settings_spec)

    def _add_item(self, spec: PageSpec) -> None:
        item = NavItem("", spec.icon, self)
        item.setObjectName(f"nav-{spec.id}")
        item.setProperty("role", "nav-item")
        item.setCheckable(True)
        item.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        item.setAccessibleName(text(spec.title_key))
        item.setAccessibleDescription(text("navigation_item_description"))
        contents = QHBoxLayout(item)
        contents.setContentsMargins(0, 0, 0, 0)
        contents.setSpacing(SIDEBAR_GAP)
        icon = Icon(
            spec.icon, ICON_SIZE, "muted", item, self._theme_manager,
        )
        label = QLabel(text(spec.title_key), item)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setAccessibleName(text(spec.title_key))
        label.setAccessibleDescription(text("navigation_item_description"))
        contents.addWidget(icon)
        contents.addWidget(label)
        contents.addStretch(1)
        item.setProperty("active", False)
        self._buttons[spec.id] = item
        self._icons[spec.id] = icon
        self._main_layout.addWidget(item)
        item.clicked.connect(
            lambda checked=False, page_id=spec.id:
            self.page_selected.emit(page_id)
        )

    def set_active(self, page_id: str) -> None:
        for item_id, button in self._buttons.items():
            active = item_id == page_id
            button.setChecked(active)
            self._icons[item_id].set_role(
                "accent" if active else "muted",
            )
            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
