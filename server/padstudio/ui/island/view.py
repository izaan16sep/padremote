from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..metrics import (
    ISLAND_COMPACT_HORIZONTAL_MARGIN,
    ISLAND_EXPANDED_HORIZONTAL_MARGIN,
    ISLAND_EXPANDED_VERTICAL_MARGIN,
    ISLAND_PEEK_SIZE,
    ISLAND_PHONE_PEEK_HEIGHT,
    ISLAND_TAB_GAP,
    ISLAND_DOT_SIZE,
)
from ..services.models import Snapshot
from ..strings import text
from ..kit.icon_chip import IconChip
from .modules import NowModule, PhoneModule, SystemModule
from .preview import IslandPreview
from .state import IslandState, winning_glance


class _FadeOverlay(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.hide()

    def set_image(self, image: QImage) -> None:
        self._image = image
        self._opacity = 1.0
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = max(0.0, min(1.0, opacity))
        if self._opacity == 0:
            self.hide()
        else:
            self.update()

    def paintEvent(self, event) -> None:
        del event
        if self._image.isNull() or self._opacity <= 0:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawImage(self.rect(), self._image)


class IslandView(QWidget):
    def __init__(
        self,
        theme_manager,
        phone: PhoneModule,
        now: NowModule,
        system: SystemModule,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.modules = {"phone": phone, "now": now, "system": system}
        self.setProperty("role", "island-content")
        self._state = IslandState.COMPACT
        self._peek_module: str | None = None
        self._enabled_modules = ("phone", "now", "system")
        self._controller = None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.glance_icon = QLabel()
        self.glance_label = QLabel()
        self.glance_icon.setAccessibleName(text("island_glance_icon"))
        self.glance_label.setAccessibleName(text("island_glance"))
        self.glance_icon.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.glance_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        compact = QWidget()
        compact.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        compact_layout = QHBoxLayout(compact)
        compact_layout.setContentsMargins(
            ISLAND_COMPACT_HORIZONTAL_MARGIN,
            0,
            ISLAND_COMPACT_HORIZONTAL_MARGIN,
            0,
        )
        compact_layout.addWidget(self.glance_icon)
        compact_layout.addWidget(self.glance_label, 1)

        self.dot = _IslandDot(theme_manager)
        self.dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.dot_page = QWidget()
        self.dot_page.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        dot_layout = QHBoxLayout(self.dot_page)
        dot_layout.setContentsMargins(0, 0, 0, 0)
        dot_layout.addWidget(self.dot, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview = IslandPreview(theme_manager, self)
        self.preview.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.phone_peek_label = QLabel()
        self.phone_peek_label.setAccessibleName(text("island_phone_peek"))
        self.phone_peek_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.phone_peek = QWidget()
        self.phone_peek.setFixedHeight(ISLAND_PHONE_PEEK_HEIGHT)
        self.phone_peek.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        phone_layout = QHBoxLayout(self.phone_peek)
        phone_layout.setContentsMargins(16, 0, 16, 0)
        phone_layout.addWidget(self.phone_peek_label)

        self.tabs = QWidget()
        tabs_layout = QGridLayout(self.tabs)
        tabs_layout.setContentsMargins(0, 0, 0, 0)
        tabs_layout.setHorizontalSpacing(ISLAND_TAB_GAP)
        tabs_layout.setVerticalSpacing(ISLAND_TAB_GAP)
        self.tab_buttons: dict[str, IconChip] = {}
        for module, label_key, icon_name in (
            ("phone", "island_module_phone", "smartphone"),
            ("now", "island_module_now", "music"),
            ("system", "island_module_system", "cpu"),
        ):
            button = IconChip(
                icon_name,
                text(label_key),
                theme_manager,
                text("island_tab_description").format(
                    module=text(label_key),
                ),
                self.tabs,
            )
            button.clicked.connect(
                lambda checked=False, selected=module:
                self._select_tab(selected)
            )
            self.tab_buttons[module] = button
        buttons = tuple(self.tab_buttons.values())
        for button in buttons:
            button.set_group_buttons(buttons)
        self._layout_tabs()

        self.module_stack = QStackedWidget()
        for module in self.modules.values():
            self.module_stack.addWidget(module)
        expanded = QWidget()
        self.expanded = expanded
        expanded_layout = QVBoxLayout(expanded)
        expanded_layout.setContentsMargins(
            ISLAND_EXPANDED_HORIZONTAL_MARGIN,
            ISLAND_EXPANDED_VERTICAL_MARGIN,
            ISLAND_EXPANDED_HORIZONTAL_MARGIN,
            ISLAND_EXPANDED_VERTICAL_MARGIN,
        )
        expanded_layout.setSpacing(ISLAND_TAB_GAP)
        expanded_layout.addWidget(self.module_stack, 1)
        expanded_layout.addWidget(self.tabs)

        self.stack = QStackedWidget(self)
        self._pages = (compact, self.dot_page, self.preview, self.phone_peek)
        for page in (*self._pages, expanded):
            self.stack.addWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stack)
        self._fade = _FadeOverlay(self)

    def set_controller(self, controller) -> None:
        self._controller = controller

    def prepare_transition(self) -> None:
        self._fade.hide()
        image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        self.render(painter, QPoint())
        painter.end()
        self._fade.set_image(image)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fade.setGeometry(self.rect())
        self._layout_tabs()

    def set_tab_icons(self, enabled: bool) -> None:
        for button in self.tab_buttons.values():
            button.set_icons_enabled(enabled)
        self._layout_tabs()

    def _layout_tabs(self) -> None:
        if not hasattr(self, "tab_buttons"):
            return
        layout = self.tabs.layout()
        while layout.count():
            layout.takeAt(0)
        columns = 2 if self.width() <= 400 else len(self.tab_buttons)
        for index, button in enumerate(self.tab_buttons.values()):
            layout.addWidget(button, index // columns, index % columns)
        layout.activate()

    def set_transition_opacity(self, opacity: float) -> None:
        self._fade.set_opacity(opacity)

    def finish_transition(self) -> None:
        self._fade.set_opacity(0.0)

    def set_glance(self, module: str, label: str, icon: str) -> None:
        self.glance_icon.setText(icon)
        self.glance_icon.setAccessibleName(icon)
        self.glance_label.setText(label)
        self.glance_label.setToolTip(label)
        self.glance_label.setAccessibleDescription(label)

    def update_snapshot(self, snapshot: Snapshot) -> None:
        for module in self.modules.values():
            module.update_snapshot(snapshot)
        glance_data = {
            module: self.modules[module].glance()
            if module != "system"
            else self.modules[module].glance(snapshot)
            for module in self._enabled_modules
        }
        selected = winning_glance(
            self._enabled_modules,
            {module: value[1] for module, value in glance_data.items()},
        )
        if selected is None:
            selected = self._enabled_modules[0]
        label, _priority, icon = glance_data[selected]
        self.set_glance(selected, label, icon)
        media = snapshot.media
        self.preview.set_content(
            media.title,
            media.artist,
            IslandPreview.decode_art(media.art),
            media.position_ms,
            media.duration_ms,
        )
        self.phone_peek_label.setText(self.modules["phone"].glance()[0])

    def set_state(
        self,
        state: IslandState,
        *,
        active_module: str,
        peek_module: str | None,
        enabled_modules: tuple[str, ...],
    ) -> None:
        self._state = state
        self._peek_module = peek_module
        self._enabled_modules = enabled_modules or ("phone",)
        self.dot.setVisible(state is IslandState.MINIMAL)
        for module, button in self.tab_buttons.items():
            button.setVisible(module in self._enabled_modules)
            button.setChecked(module == active_module)
            button.refresh_accessibility()
        if state is IslandState.MINIMAL:
            self.stack.setCurrentWidget(self.dot_page)
        elif state is IslandState.PEEK:
            self.stack.setCurrentWidget(
                self.phone_peek if peek_module == "phone" else self.preview
            )
        elif state is IslandState.EXPANDED:
            module = (
                active_module
                if active_module in self._enabled_modules
                else self._enabled_modules[0]
            )
            self.module_stack.setCurrentWidget(self.modules[module])
            self.stack.setCurrentWidget(self.expanded)
        else:
            self.stack.setCurrentWidget(self._pages[0])
        self.module_stack.layout().activate()
        self._layout_tabs()
        self.expanded.layout().activate()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._controller is not None:
            self._controller.click()
            event.accept()
            return
        super().mousePressEvent(event)

    def enterEvent(self, event) -> None:
        if self._controller is not None:
            self._controller.pointer_enter()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._controller is not None:
            self._controller.pointer_leave()
        super().leaveEvent(event)

    def _select_tab(self, module: str) -> None:
        for name, button in self.tab_buttons.items():
            button.setChecked(name == module)
        self._select_module(module)

    def _select_module(self, module: str) -> None:
        if self._controller is not None:
            self._controller.select_tab(module)


class _IslandDot(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setFixedSize(ISLAND_DOT_SIZE, ISLAND_DOT_SIZE)
        self.theme_manager.theme_changed.connect(self.update)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme_manager.color("accent"))
        painter.drawEllipse(self.rect())
