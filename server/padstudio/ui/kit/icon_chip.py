from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QPushButton, QSizePolicy

from ..metrics import ICON_SIZE, ISLAND_HIT
from .icon import make_icon


class IconChip(QPushButton):
    def __init__(
        self,
        icon_name: str,
        label: str,
        theme_manager,
        description: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.icon_name = icon_name
        self.label = label
        self.description = description or label
        self.theme_manager = theme_manager
        self._icons_enabled = True
        self._group_buttons: tuple[IconChip, ...] = ()
        self.setCheckable(True)
        self.setProperty("role", "icon-chip")
        self.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.setMaximumHeight(ISLAND_HIT)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.refresh_accessibility()
        self.theme_manager.theme_changed.connect(self._theme_changed)
        self.toggled.connect(self._sync_state)
        self._sync_state(self.isChecked())

    def set_group_buttons(self, buttons: tuple[IconChip, ...]) -> None:
        self._group_buttons = buttons

    def set_icons_enabled(self, enabled: bool) -> None:
        self._icons_enabled = enabled
        self._sync_state(self.isChecked())

    def _theme_changed(self, _theme) -> None:
        self._sync_state(self.isChecked())

    def refresh_accessibility(self) -> None:
        self.setAccessibleName(self.label)
        self.setAccessibleDescription(self.description)
        self.setToolTip(self.label)

    def _sync_state(self, checked: bool) -> None:
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.refresh_accessibility()
        if self._icons_enabled:
            colors = self.theme_manager.theme.colors
            self.setIcon(make_icon(
                self.icon_name,
                ICON_SIZE,
                colors["muted"],
                colors["on_accent"],
                self.devicePixelRatioF(),
            ))
            self.setText(self.label if checked else "")
        else:
            self.setIcon(QIcon())
            self.setText(self.label)
        width = (
            ISLAND_HIT
            if self._icons_enabled and not checked
            else max(ISLAND_HIT, self.sizeHint().width())
        )
        self.setFixedWidth(width)
        self.setFixedHeight(ISLAND_HIT)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self._group_buttons:
            buttons = tuple(button for button in self._group_buttons if button.isVisible())
            if buttons:
                index = buttons.index(self)
                step = -1 if event.key() == Qt.Key.Key_Left else 1
                target = buttons[(index + step) % len(buttons)]
                target.setFocus(Qt.FocusReason.TabFocusReason)
                target.click()
                event.accept()
                return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        colors = self.theme_manager.theme.colors
        self.setStyleSheet(
            "border: 4px solid "
            f"{colors['on_accent'] if self.isChecked() else colors['accent']};"
        )

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.setStyleSheet("")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_state(self.isChecked())

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in {
            QEvent.Type.DevicePixelRatioChange,
            QEvent.Type.ScreenChangeInternal,
        }:
            self._sync_state(self.isChecked())
