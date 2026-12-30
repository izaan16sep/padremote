from __future__ import annotations

import os

from PySide6.QtCore import (
    QEvent, QMimeData, QPoint, Qt, QTimer, QPropertyAnimation,
)
from PySide6.QtGui import (
    QColor, QDrag, QKeySequence, QLinearGradient, QPainter, QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ...core.theme.model import Theme
from ..island.modules import NowModule, PhoneModule, SystemModule
from ..island.settings_watcher import SettingsWatcher
from ..island.state import IslandState
from ..island.styles import STYLES, shape_for, style_for, style_radius
from ..island.surface import IslandSurface
from ..island.view import IslandView
from ..services.models import (
    MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
)
from ..services.ipc_worker import IpcWorker
from ..island.coexist import conflicting_executables, conflict_message
from ..island.geometry import island_size
from ..island.placement import compute_rect
from ..island.state import IslandState
from ..island.styles import style_for
from ..focus import set_visual_tab_order
from ..strings import text
from ..kit.icon import Icon
from ..kit.banner import Banner
from ..kit.pill import Pill
from ..kit.segmented import SegmentedControl
from ..kit.settings_row import SettingsRow
from ..kit.slider import Slider
from ..kit.toast import Toast
from ..kit.toggle import Toggle
from ..kit.screen_map import ScreenMap
from ..metrics import (
    ISLAND_OFFSET_DP,
    ISLAND_OFFSET_ALONG_MAX_DP,
    ISLAND_OFFSET_ALONG_MIN_DP,
    ISLAND_OFFSET_MAX_DP,
    ISLAND_OFFSET_MIN_DP,
    ISLAND_PERCENT_SCALE,
    ISLAND_STAGE_GRADIENT_END,
    ISLAND_STAGE_GRADIENT_START,
    ISLAND_STAGE_MIN_HEIGHT,
    ISLAND_STAGE_PADDING,
    ISLAND_COEXIST_POLL_MS,
)
from ..island.placement import Placement, Screen
from ...core.settings import reset_island_position
from ...winapi.monitors import ScreenWatcher, screen_descriptors
from ...winapi.privacy import read_privacy_status
from ...winapi.capture import capture_exclusion_supported
from ...winapi.windows_scan import list_windows, visible_executables
from ..shell.pages import Page
from ._island_preview import MiniIslandStage


_MODULES = {
    "phone": ("island_module_phone", "island_module_phone_description", "smartphone"),
    "now": ("island_module_now", "island_module_now_description", "music"),
    "system": ("island_module_system", "island_module_system_description", "cpu"),
    "home": ("island_module_home", "island_module_home_description", "house"),
    "controls": (
        "island_module_controls", "island_module_controls_description",
        "sliders-horizontal",
    ),
    "apps": ("island_module_apps", "island_module_apps_description", "app-window"),
    "settings": (
        "island_module_settings", "island_module_settings_description",
        "settings",
    ),
    "timers": ("island_module_timers", "island_module_timers_description", "timer"),
    "clipboard": (
        "island_module_clipboard", "island_module_clipboard_description",
        "clipboard",
    ),
    "shelf": ("island_module_shelf", "island_module_shelf_description", "folder-down"),
    "scenes": (
        "island_module_scenes", "island_module_scenes_description",
        "clapperboard",
    ),
}
_DEMO_SNAPSHOT = Snapshot(
    phone=PhoneSnapshot(connected=True, name="PadRemote demo", available=True),
    media=MediaSnapshot(
        title="Golden Hour",
        artist="PadRemote demo",
        status="playing",
        position_ms=42_000,
        duration_ms=100_000,
        volume=62,
        available=True,
    ),
    system=SystemSnapshot(cpu=27, ram=48, gpu=12),
)


class _SectionCard(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("role", "section-card")
        self.setAccessibleName(title)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 8)
        self._layout.setSpacing(0)
        heading = QLabel(title)
        heading.setAccessibleName(title)
        heading.setProperty("role", "section-heading")
        heading.setContentsMargins(16, 12, 16, 8)
        self._layout.addWidget(heading)
        self._separators: dict[QWidget, QFrame] = {}
        self._has_content = False

    def add_row(self, row: QWidget) -> QFrame | None:
        divider = self._add_divider() if self._has_content else None
        self._layout.addWidget(row)
        if divider is not None:
            self._separators[row] = divider
        self._has_content = True
        return divider

    def add_content(self, widget: QWidget) -> None:
        if self._has_content:
            self._add_divider()
        self._layout.addWidget(widget)
        self._has_content = True

    def set_row_visible(self, row: QWidget, visible: bool) -> None:
        row.setVisible(visible)
        divider = self._separators.get(row)
        if divider is not None:
            divider.setVisible(visible)

    def _add_divider(self) -> QFrame:
        divider = QFrame(self)
        divider.setFixedHeight(1)
        divider.setProperty("role", "divider")
        self._layout.addWidget(divider)
        return divider


class _PreviewController:
    def __init__(self, stage: "_IslandPreviewStage") -> None:
        self.stage = stage

    def click(self) -> None:
        pass

    def pointer_enter(self) -> None:
        pass

    def pointer_leave(self) -> None:
        pass

    def select_tab(self, module: str) -> None:
        self.stage.set_active_module(module)


class _PreviewBackdrop(QFrame):
    def paintEvent(self, event) -> None:
        del event
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(ISLAND_STAGE_GRADIENT_START))
        gradient.setColorAt(1, QColor(ISLAND_STAGE_GRADIENT_END))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(self.rect(), 10, 10)


class _IslandPreviewStage(QFrame):
    def __init__(self, theme_manager, settings, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.settings = settings
        self.setProperty("role", "preview-stage")
        self.setAccessibleName("Live Island preview")
        self.setAccessibleDescription(
            "Demo data: Golden Hour by PadRemote demo, volume 62 percent, "
            "brightness 80 percent."
        )
        self.setMinimumHeight(176)
        self.mode = "resting"
        self.active_module = "now"
        self.demo_volume = 62
        self.demo_brightness = 80
        self.brightness_available = True
        self._page_visible = False

        self.stage_canvas = _PreviewBackdrop(self)
        self.stage_canvas.setAccessibleName("Island preview stage")
        self.scroll_area = QScrollArea(self.stage_canvas)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded,
        )
        self.scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        self.scroll_area.setStyleSheet(
            "QScrollArea { background: transparent; border: 0; }",
        )
        self.scroll_area.viewport().setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True,
        )
        self.stage_content = QWidget()
        self.stage_content.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True,
        )
        self.stage_content.installEventFilter(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.stage_content)

        self.phone_module = PhoneModule(self)
        self.now_module = NowModule(parent=self)
        self.system_module = SystemModule(self)
        self.island_view = IslandView(
            theme_manager,
            self.phone_module,
            self.now_module,
            self.system_module,
        )
        self.island_view.set_controller(_PreviewController(self))
        self.island_view.update_snapshot(_DEMO_SNAPSHOT)
        self._apply_demo_art()
        self.island_view.set_glance(
            "now",
            self.now_module.glance()[0],
            self.now_module.glance()[2],
        )
        self.island_surface = IslandSurface(theme_manager, self.stage_content)
        self.island_view.setParent(self.island_surface)
        surface_layout = QVBoxLayout(self.island_surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)
        surface_layout.addWidget(self.island_view)

        controls = QWidget(self)
        controls_layout = QHBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(8)
        self._mode_order = ("resting", "volume", "brightness", "open")
        self.state_control = SegmentedControl(
            [
                text("island_preview_resting"),
                text("island_preview_volume"),
                text("island_preview_brightness"),
                text("island_preview_open"),
            ],
            controls,
        )
        self.state_control.setAccessibleName("Island preview state")
        self.state_control.buttons[0].setChecked(True)
        for button, mode in zip(
            self.state_control.buttons, self._mode_order,
        ):
            button.clicked.connect(
                lambda _checked=False, target=mode: self.set_mode(target)
            )
        controls_layout.addWidget(self.state_control)
        controls_layout.addStretch(1)
        self.play_button = QPushButton(text("island_preview_play"))
        self.play_button.setAccessibleName(text("island_preview_play"))
        self.play_button.clicked.connect(self._toggle_demo)
        controls_layout.addWidget(self.play_button)

        self.brightness_label = QLabel(text("island_brightness_unavailable"))
        self.brightness_label.setAccessibleName(
            text("island_brightness_unavailable")
        )
        self.brightness_label.setProperty("role", "muted")
        self.brightness_label.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(controls)
        canvas_layout = QVBoxLayout(self.stage_canvas)
        canvas_layout.setContentsMargins(10, 0, 10, 0)
        canvas_layout.setSpacing(0)
        canvas_layout.addWidget(self.scroll_area)
        layout.addWidget(self.stage_canvas)
        layout.addWidget(self.brightness_label)

        self.demo_timer = QTimer(self)
        self.demo_timer.setInterval(2000)
        self.demo_timer.timeout.connect(self._advance_demo)
        self._demo_running = False
        self._fade_animation = None
        self.theme_manager.theme_changed.connect(self._theme_changed)
        self._sync_state()

    def set_page_visible(self, visible: bool) -> None:
        self._page_visible = visible
        if visible and self._demo_running:
            self.demo_timer.start()
        else:
            self.demo_timer.stop()

    def sync_settings(self) -> None:
        self._sync_state()

    def crossfade(self) -> None:
        effect = QGraphicsOpacityEffect(self.island_surface)
        self.island_surface.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(150)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.finished.connect(
            lambda: self.island_surface.setGraphicsEffect(None)
        )
        self._fade_animation = animation
        animation.start()

    def set_brightness_available(self, available: bool) -> None:
        self.brightness_available = bool(available)
        self.brightness_label.setVisible(not self.brightness_available)
        self._sync_state()

    def set_mode(self, mode: str) -> None:
        if mode not in self._mode_order:
            raise ValueError(f"Unknown Island preview mode: {mode}")
        self.mode = mode
        index = self._mode_order.index(mode)
        button = self.state_control.buttons[index]
        if not button.isChecked():
            button.setChecked(True)
        self._sync_state()

    def set_active_module(self, module: str) -> None:
        if module not in self.island_view.modules:
            return
        self.active_module = module
        self._sync_state()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_state()

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.stage_content
            and event.type() == QEvent.Type.Resize
        ):
            self._position_island()
        return super().eventFilter(watched, event)

    def _theme_changed(self, _theme: Theme) -> None:
        self.update()
        self.stage_canvas.update()
        self._apply_demo_art()
        self._sync_state()

    def _apply_demo_art(self) -> None:
        swatch = QPixmap(self.now_module.art.size())
        swatch.fill(QColor(self.theme_manager.theme.colors["accent"]))
        self.now_module.art.setPixmap(swatch)

    def _sync_state(self) -> None:
        if not hasattr(self, "island_view"):
            return
        scale = self.settings.get("island_scale")
        if isinstance(scale, bool) or not isinstance(scale, int):
            scale = 100
        preview_scale = max(ISLAND_PERCENT_SCALE, scale)
        modules = self.settings.get("island_modules")
        enabled = tuple(
            module for module in modules
            if module in _MODULES
        ) if isinstance(modules, list) else tuple(_MODULES)
        enabled = enabled or ("phone",)
        if self.active_module not in enabled:
            self.active_module = enabled[0]
        spec = style_for(self.settings.get("island_style"))
        self.last_synced_settings = {
            "island_scale": scale,
            "preview_scale": preview_scale,
            "island_size_preset": self.settings.get("island_size_preset"),
            "island_shape": self.settings.get("island_shape"),
            "island_idle_style": self.settings.get("island_idle_style"),
            "island_modules": enabled,
            "island_tab_icons": self.settings.get("island_tab_icons"),
            "island_priority_mode": self.settings.get("island_priority_mode"),
            "island_style": spec.id,
            "preview_mode": self.mode,
            "active_module": self.active_module,
        }
        self.island_surface.set_style(spec.id)
        shape_override = self.settings.get("island_shape")
        if not isinstance(shape_override, str):
            shape_override = "auto"
        self.island_surface.set_shape(shape_override, "top")
        self.island_view.set_tab_icons(
            self.settings.get("island_tab_icons") == "icons",
        )
        if self.mode == "open":
            state = IslandState.EXPANDED
            peek_kind = None
            bar_kind = None
            bar_value = 0
        elif self.mode in {"volume", "brightness"}:
            state = IslandState.PEEK
            peek_kind = "bar"
            bar_kind = self.mode
            bar_value = (
                self.demo_brightness if bar_kind == "brightness"
                else self.demo_volume
            )
        else:
            peek_kind = None
            bar_kind = None
            bar_value = 0
            state = IslandState.COMPACT
        self.island_view.set_state(
            state,
            active_module=self.active_module,
            peek_module=None,
            enabled_modules=enabled,
            peek_kind=peek_kind,
            bar_kind=bar_kind,
            bar_value=bar_value,
            bar_muted=False,
            style_id=spec.id,
        )
        self.island_view.set_priority_mode(
            self.settings.get("island_priority_mode")
        )
        if state is IslandState.COMPACT:
            if spec.resting == "pods":
                self.island_view.set_glance(
                    "phone", "9:41", text("island_phone_icon"),
                )
                self.island_view.activity_label.setText("Golden Hour")
                self.island_view.activity_label.setAccessibleName(
                    "Golden Hour",
                )
            else:
                self.island_view.set_glance(
                    "now", "Golden Hour", text("island_now_icon"),
                )
                self.island_view.activity_label.setText("9:41")
                self.island_view.activity_label.setAccessibleName("9:41")
            self.island_view.activity_label.show()
        from ..island.geometry import island_size
        size = island_size(
            state, scale=preview_scale, module=self.active_module,
            style_id=spec.id, peek_kind=peek_kind,
            size_preset=self.settings.get("island_size_preset"),
        )
        width = size.width
        height = size.height
        self.island_surface.setFixedSize(width, height)
        self.island_view.setFixedSize(width, height)
        self.island_view.stack.setFixedSize(width, height)
        stage_height = max(
            ISLAND_STAGE_MIN_HEIGHT,
            height + 2 * ISLAND_STAGE_PADDING,
        )
        self.stage_content.setMinimumSize(width + 32, stage_height)
        self.scroll_area.setFixedHeight(stage_height)
        self.stage_canvas.setFixedHeight(stage_height)
        controls_height = self.state_control.parentWidget().sizeHint().height()
        label_height = (
            self.brightness_label.sizeHint().height()
            if self.brightness_label.isVisible()
            else 0
        )
        required_height = (
            stage_height + controls_height + label_height
            + self.layout().spacing() * 2
        )
        self.setMinimumHeight(max(176, required_height))
        top = (
            0
            if spec.joined_edge or spec.shape == "bare"
            else ISLAND_STAGE_PADDING
        )
        self.island_surface.move(self.island_surface.x(), top)
        self._position_island()
        self.island_surface.set_corner_radius(style_radius(
            spec,
            state.value,
            width,
            height,
            scale=preview_scale,
            theme_island_radius=self.theme_manager.theme.shape.island,
            theme_large_radius=self.theme_manager.theme.shape.large,
            theme_medium_radius=self.theme_manager.theme.shape.medium,
            shape_override=shape_override,
        ))
        self.island_surface.raise_()
        self.island_view.update()

    def _position_island(self) -> None:
        if not hasattr(self, "island_surface"):
            return
        content_width = self.stage_content.width()
        width = self.island_surface.width()
        left = max(
            8,
            min(content_width - width - 8, (content_width - width) // 2),
        )
        self.island_surface.move(left, self.island_surface.y())

    def _toggle_demo(self) -> None:
        self._demo_running = not self._demo_running
        label = (
            text("island_preview_pause") if self._demo_running
            else text("island_preview_play")
        )
        self.play_button.setText(label)
        self.play_button.setAccessibleName(label)
        if self._demo_running and self._page_visible:
            self.demo_timer.start()
        else:
            self.demo_timer.stop()

    def _advance_demo(self) -> None:
        index = self._mode_order.index(self.mode)
        self.set_mode(self._mode_order[(index + 1) % len(self._mode_order)])


class _StyleTile(QPushButton):
    def __init__(
        self, name: str, description: str, theme_manager, selected: bool,
        parent=None, *, style_id: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.name = name
        self.description = description
        self.style_id = style_for(style_id).id if style_id is not None else "float"
        self.setCheckable(True)
        self.setChecked(selected)
        self.setProperty("role", "style-tile")
        self.setAccessibleName(f"{name}. {description}")
        self.setAccessibleDescription(description)
        self.setToolTip(description)
        self.setMinimumWidth(168)
        self.setFixedHeight(160)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.mini_stage = MiniIslandStage(theme_manager, self.style_id, self)
        layout.addWidget(self.mini_stage)
        title_row = QWidget(self)
        title_layout = QHBoxLayout(title_row)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(6)
        self.name_label = QLabel(name, title_row)
        self.name_label.setAccessibleName(name)
        title_layout.addWidget(self.name_label)
        self.default_badge = QLabel(text("island_style_default"), title_row)
        self.default_badge.setProperty("role", "muted")
        self.default_badge.setVisible(self.style_id == "float")
        title_layout.addWidget(self.default_badge)
        title_layout.addStretch(1)
        self.check_label = QLabel("✓", title_row)
        self.check_label.setAccessibleName(text("island_style_selected"))
        title_layout.addWidget(self.check_label)
        layout.addWidget(title_row)
        self.description_label = QLabel(description, self)
        self.description_label.setWordWrap(True)
        self.description_label.setMaximumHeight(40)
        self.description_label.setProperty("role", "muted")
        self.description_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        layout.addWidget(self.description_label)
        self.name_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.default_badge.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.check_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.mini_stage.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True,
        )
        self.toggled.connect(self._sync_selected)
        self._sync_selected()

    def _sync_selected(self, selected: bool | None = None) -> None:
        selected = self.isChecked() if selected is None else selected
        self.check_label.setVisible(selected)
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)


class _DragHandle(QLabel):
    def __init__(self, module: str, parent=None) -> None:
        super().__init__("::", parent)
        self.module = module
        self.setAccessibleName(f"Reorder {_MODULES[module][0]}")
        self.setAccessibleDescription("Drag to change module order")
        self.setToolTip(self.accessibleDescription())
        self._start_position: QPoint | None = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_position = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._start_position is None
            or not event.buttons() & Qt.MouseButton.LeftButton
            or (event.position().toPoint() - self._start_position).manhattanLength()
            < self.startDragDistance()
        ):
            event.accept()
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setText(self.module)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)
        self._start_position = None
        event.accept()


class _ModuleCard(QFrame):
    def __init__(self, module: str, page: "IslandPage", parent=None) -> None:
        super().__init__(parent)
        self.module = module
        self.page = page
        self.setAcceptDrops(True)
        self.setProperty("role", "module-card")
        self.setAccessibleName(text(_MODULES[module][0]))
        self.setMinimumHeight(72)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)
        self.icon = Icon(
            _MODULES[module][2],
            20,
            "muted",
            self,
            page.theme_manager,
        )
        layout.addWidget(self.icon)
        labels = QWidget(self)
        labels_layout = QVBoxLayout(labels)
        labels_layout.setContentsMargins(0, 0, 0, 0)
        labels_layout.setSpacing(2)
        self.name_label = QLabel(text(_MODULES[module][0]), labels)
        self.name_label.setAccessibleName(self.name_label.text())
        self.description_label = QLabel(text(_MODULES[module][1]), labels)
        self.description_label.setAccessibleName(self.description_label.text())
        self.description_label.setProperty("role", "muted")
        self.description_label.setWordWrap(False)
        labels_layout.addWidget(self.name_label)
        labels_layout.addWidget(self.description_label)
        layout.addWidget(labels, 1)
        self.position_label = QLabel("", self)
        self.position_label.setAccessibleName("Module position")
        layout.addWidget(self.position_label)
        self.toggle = Toggle(parent=self)
        self.toggle.setAccessibleName(
            text("island_module_enable").format(
                module=text(_MODULES[module][0]),
            )
        )
        self.toggle.setAccessibleDescription(text("island_module_toggle_help"))
        self.toggle.setToolTip(text("island_module_toggle_help"))
        self.toggle.setChecked(module in page._order)
        self.toggle.toggled.connect(
            lambda checked, selected=module:
            page._module_toggled(selected, checked)
        )
        layout.addWidget(self.toggle)
        self.drag_handle = _DragHandle(module, self)
        layout.addWidget(self.drag_handle)
        for key, delta in (("Alt+Up", -1), ("Alt+Down", 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(
                lambda selected=module, step=delta:
                page._move_module(selected, step)
            )
        self._shortcuts = self.findChildren(QShortcut)

    def set_position(self, position: int | None) -> None:
        label = str(position) if position is not None else "Off"
        self.position_label.setText(label)
        self.position_label.setAccessibleName(f"Position {label}")

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().text() in self.page.module_cards:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        source = event.mimeData().text()
        if source in self.page.module_cards:
            self.page._reorder_module(source, self.module)
            event.acceptProposedAction()
        else:
            event.ignore()


class IslandPage(Page):
    def __init__(
        self, settings, theme_manager, navigate=None, parent=None, *,
        brightness_reader=None,
    ) -> None:
        super().__init__("island", parent)
        self.settings = settings
        self.theme_manager = theme_manager
        self.navigate = navigate
        self._order = self._enabled_modules()
        self._syncing = False
        self._settings_watcher: SettingsWatcher | None = None
        self._last_external_signature: tuple[object, ...] | None = None

        self.status_pill = Pill()
        self.status_pill.setAccessibleDescription("Island visibility status")
        self.visible_toggle = Toggle(text("island_show_title"), self)
        self.visible_toggle.setAccessibleName(text("island_show_title"))
        self.visible_toggle.setChecked(
            self.settings.get("island_enabled") is True
        )
        self.visible_toggle.toggled.connect(self._visibility_changed)

        root = self.layout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.preview_stage = _IslandPreviewStage(
            theme_manager, settings, self,
        )
        root.addWidget(self.preview_stage)
        self.conflict_host = QWidget(self)
        self.conflict_host_layout = QVBoxLayout(self.conflict_host)
        self.conflict_host_layout.setContentsMargins(0, 0, 0, 0)
        self.conflict_banner: Banner | None = None
        self._conflict_scan_input = None
        self.conflict_timer = QTimer(self)
        self.conflict_timer.setInterval(ISLAND_COEXIST_POLL_MS)
        self.conflict_timer.timeout.connect(self._request_conflict_scan)
        root.addWidget(self.conflict_host)
        self.conflict_host.hide()

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAccessibleName(text("island_title"))
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        self.scroll = scroll
        scroll.viewport().installEventFilter(self)
        content = QWidget()
        content.setProperty("role", "background")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 24)
        content_layout.setSpacing(12)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        self.style_section = _SectionCard(text("island_style_heading"), content)
        self.style_grid_widget = QWidget(self.style_section)
        self.style_grid = QGridLayout(self.style_grid_widget)
        self.style_grid.setContentsMargins(16, 0, 16, 12)
        self.style_grid.setHorizontalSpacing(12)
        self.style_grid.setVerticalSpacing(12)
        self.style_group = QButtonGroup(self)
        self.style_group.setExclusive(True)
        current_style = style_for(self.settings.get("island_style")).id
        self.style_tiles: dict[str, _StyleTile] = {}
        self.style_buttons: list[_StyleTile] = []
        for spec in STYLES:
            tile = _StyleTile(
                text(spec.name_key),
                text(spec.summary_key),
                theme_manager,
                spec.id == current_style,
                self.style_grid_widget,
                style_id=spec.id,
            )
            tile.clicked.connect(
                lambda checked=False, selected=spec.id:
                self._select_style(selected)
            )
            tile.toggled.connect(
                lambda checked, selected=spec.id:
                self._style_tile_toggled(selected, checked)
            )
            self.style_group.addButton(tile)
            self.style_tiles[spec.id] = tile
            self.style_buttons.append(tile)
        self.float_tile = self.style_tiles["float"]
        self.style_section.add_content(self.style_grid_widget)
        self.match_colours_row = QWidget(self.style_section)
        match_layout = QHBoxLayout(self.match_colours_row)
        match_layout.setContentsMargins(16, 0, 16, 10)
        match_layout.setSpacing(8)
        self.selected_style_label = QLabel("", self.match_colours_row)
        self.selected_style_label.setProperty("role", "muted")
        match_layout.addWidget(self.selected_style_label, 1)
        self.match_colours_button = QPushButton(
            text("island_match_colours"), self.match_colours_row,
        )
        self.match_colours_button.setAccessibleName(
            text("island_match_colours")
        )
        self.match_colours_button.setToolTip(
            text("island_match_colours_description")
        )
        self.match_colours_button.clicked.connect(self._match_colours)
        match_layout.addWidget(self.match_colours_button)
        self.style_section.add_content(self.match_colours_row)
        content_layout.addWidget(self.style_section)

        self.appearance = _SectionCard(
            text("island_appearance_heading"), content,
        )
        self.look_row = SettingsRow(
            text("island_look"), text("island_look_description"), content,
        )
        look_content = QWidget(self.look_row)
        look_layout = QHBoxLayout(look_content)
        look_layout.setContentsMargins(0, 0, 0, 0)
        look_layout.setSpacing(8)
        self.look_swatch = QFrame(look_content)
        self.look_swatch.setFixedSize(20, 20)
        look_layout.addWidget(self.look_swatch)
        self.look_name = QLabel("", look_content)
        self.look_name.setAccessibleName(text("island_look"))
        look_layout.addWidget(self.look_name)
        self.change_look = QPushButton(text("island_change_look"))
        self.change_look.setAccessibleName(text("island_change_look"))
        self.change_look.clicked.connect(self._open_looks)
        look_layout.addWidget(self.change_look)
        self.look_row.layout().addWidget(look_content)
        self.appearance.add_row(self.look_row)

        self.tab_style_row, self.tab_style = self._segmented_row(
            "island_tab_style",
            "island_tab_style_description",
            ("island_tab_icons", "island_tab_labels"),
            ("icons", "labels"),
            self.settings.get("island_tab_icons"),
            "island_tab_icons",
        )
        self.tab_style_control = self.tab_style
        self.appearance.add_row(self.tab_style_row)

        self.size_row, self.scale, self.scale_value = self._slider_row(
            "island_size", "island_size_description",
            "island_scale", 75, 150, 5, "%",
        )
        self.appearance.add_row(self.size_row)
        self.reduce_motion_row, self.reduce_motion = self._segmented_row(
            "island_reduce_motion",
            "island_reduce_motion_description",
            ("island_motion_system", "island_motion_on", "island_motion_off"),
            ("system", "on", "off"),
            self.settings.get("ui_reduce_motion"),
            "ui_reduce_motion",
        )
        self.reduce_motion_control = self.reduce_motion
        self.appearance.add_row(self.reduce_motion_row)
        content_layout.addWidget(self.appearance)

        self.behaviour = _SectionCard(
            text("island_behaviour_heading"), content,
        )
        self.idle_row, self.idle = self._segmented_row(
            "island_idle_style",
            "island_idle_style_description",
            ("island_compact", "island_minimal"),
            ("compact", "minimal"),
            self.settings.get("island_idle_style"),
            "island_idle_style",
        )
        self.idle_control = self.idle
        self.behaviour.add_row(self.idle_row)
        self.priority_row, self.priority = self._segmented_row(
            "island_priority_mode",
            "island_priority_mode_description",
            ("island_priority_auto", "island_priority_order"),
            ("auto", "order"),
            self.settings.get("island_priority_mode"),
            "island_priority_mode",
        )
        self.priority_control = self.priority
        self.behaviour.add_row(self.priority_row)
        self.open_on_row, self.open_on = self._segmented_row(
            "island_open_with",
            "island_open_with_description",
            ("island_click", "island_hover"),
            ("click", "hover"),
            self.settings.get("island_open_on"),
            "island_open_on",
        )
        self.open_on_control = self.open_on
        self.behaviour.add_row(self.open_on_row)
        self.hover_row, self.hover, self.hover_value = self._slider_row(
            "island_hover_delay", "island_hover_delay_description",
            "island_hover_delay_ms", 0, 1000, 50, " ms",
        )
        self.behaviour.add_row(self.hover_row)
        self.hover_separator = self.behaviour._separators.get(self.hover_row)
        self.behaviour.set_row_visible(
            self.hover_row, self.settings.get("island_open_on") == "hover",
        )
        self.hide_fullscreen_row = self._toggle_row(
            "island_hide_fullscreen",
            "island_hide_fullscreen_description",
            "island_hide_fullscreen",
        )
        self.behaviour.add_row(self.hide_fullscreen_row)
        self.visibility_row, self.visibility = self._segmented_row(
            "island_visibility_mode",
            "island_visibility_mode_description",
            (
                "island_visibility_always",
                "island_visibility_auto_hide",
                "island_visibility_edge_reveal",
                "island_visibility_when_active",
            ),
            ("always", "auto_hide", "edge_reveal", "when_active"),
            self.settings.get("island_visibility"),
            "island_visibility",
        )
        self.behaviour.add_row(self.visibility_row)
        self.autohide_row, self.autohide, self.autohide_value = self._slider_row(
            "island_autohide_delay",
            "island_autohide_delay_description",
            "island_autohide_s",
            1,
            60,
            1,
            " s",
        )
        self.behaviour.add_row(self.autohide_row)
        self.capture_row = self._toggle_row(
            "island_capture_exclusion",
            "island_capture_exclusion_description",
            "island_hide_from_capture",
        )
        self.capture_toggle = self.capture_row.toggle
        self.capture_row.toggle.setEnabled(capture_exclusion_supported())
        self.capture_row.toggle.setToolTip(
            text("island_capture_exclusion_description")
            if capture_exclusion_supported()
            else text("island_capture_unsupported")
        )
        self.behaviour.add_row(self.capture_row)
        self.blur_row, self.blur = self._segmented_row(
            "island_blur",
            "island_blur_description",
            ("island_blur_off", "island_blur_auto"),
            ("off", "auto"),
            self.settings.get("island_blur"),
            "island_blur",
        )
        self.blur.setAccessibleName(text("island_blur"))
        self.blur.buttons[1].setEnabled(capture_exclusion_supported())
        self.blur.buttons[1].setToolTip(
            text("island_blur_auto")
            if capture_exclusion_supported()
            else text("island_blur_unsupported")
        )
        self.behaviour.add_row(self.blur_row)
        self.smart_glass_row = self._toggle_row(
            "island_smart_glass",
            "island_smart_glass_description",
            "island_smart_glass",
        )
        self.smart_glass_toggle = self.smart_glass_row.toggle
        self.behaviour.add_row(self.smart_glass_row)
        self.privacy_row = self._toggle_row(
            "island_privacy_dots",
            "island_privacy_dots",
            "island_privacy_dots",
        )
        self.privacy_toggle = self.privacy_row.toggle
        self.behaviour.add_row(self.privacy_row)
        self.privacy_status = QLabel(text("island_privacy_unavailable"), content)
        self.privacy_status.setProperty("role", "muted")
        self.privacy_status.setWordWrap(True)
        self.behaviour.add_content(self.privacy_status)
        self.game_mode_row = self._toggle_row(
            "island_game_mode",
            "island_game_mode_description",
            "game_mode",
        )
        self.game_mode_toggle = self.game_mode_row.toggle
        self.behaviour.add_row(self.game_mode_row)
        self.game_mode_warning = QLabel(text("island_game_mode_warning"), content)
        self.game_mode_warning.setProperty("role", "warning")
        self.game_mode_warning.setWordWrap(True)
        self.behaviour.add_content(self.game_mode_warning)
        self.game_strip_row = self._toggle_row(
            "island_game_mode_strip",
            "island_game_mode_strip",
            "game_mode_strip",
        )
        self.game_strip_toggle = self.game_strip_row.toggle
        self.behaviour.add_row(self.game_strip_row)
        self.hide_apps_section = _SectionCard(
            text("island_hide_apps_title"), content,
        )
        hide_apps_description = QLabel(
            text("island_hide_over_apps_description"),
            self.hide_apps_section,
        )
        hide_apps_description.setProperty("role", "muted")
        hide_apps_description.setWordWrap(True)
        hide_apps_description.setContentsMargins(16, 0, 16, 8)
        self.hide_apps_section.add_content(hide_apps_description)
        self.hide_apps_input = QLineEdit(self.hide_apps_section)
        self.hide_apps_input.setPlaceholderText(text("island_app_name_placeholder"))
        self.hide_apps_input.setAccessibleName(text("island_hide_over_apps"))
        self.hide_apps_input.returnPressed.connect(self._add_hide_app)
        add_app = QPushButton(text("island_app_add"), self.hide_apps_section)
        add_app.clicked.connect(self._add_hide_app)
        input_row = QWidget(self.hide_apps_section)
        input_layout = QHBoxLayout(input_row)
        input_layout.setContentsMargins(16, 0, 16, 8)
        input_layout.addWidget(self.hide_apps_input, 1)
        input_layout.addWidget(add_app)
        self.hide_apps_section.add_content(input_row)
        self.running_apps_label = QLabel(text("island_running_apps"), self.hide_apps_section)
        self.running_apps_label.setProperty("role", "muted")
        self.hide_apps_section.add_content(self.running_apps_label)
        self.hide_apps_list = QListWidget(self.hide_apps_section)
        self.hide_apps_list.setAccessibleName(text("island_hide_over_apps"))
        self.hide_apps_list.setMaximumHeight(144)
        self.hide_apps_list.itemChanged.connect(self._hide_app_item_changed)
        self.hide_apps_section.add_content(self.hide_apps_list)
        content_layout.addWidget(self.hide_apps_section)
        self._running_app_names: list[str] = []
        self._awareness_worker = IpcWorker(
            None,
            jobs={
                "visible_apps": visible_executables,
                "privacy": self._privacy_status_job,
                "conflicts": self._conflict_scan_job,
            },
        )
        self._awareness_worker.result.connect(self._awareness_result)
        self.volume_bar_row = self._toggle_row(
            "island_bar_volume",
            "island_bar_volume_description",
            "island_bar_volume",
        )
        self.volume_bar_toggle = self.volume_bar_row.toggle
        self.behaviour.add_row(self.volume_bar_row)
        self.brightness_bar_row = self._toggle_row(
            "island_bar_brightness",
            "island_bar_brightness_description",
            "island_bar_brightness",
        )
        self.brightness_bar_toggle = self.brightness_bar_row.toggle
        self.behaviour.add_row(self.brightness_bar_row)
        content_layout.addWidget(self.behaviour)

        self.modules_section = _SectionCard(
            text("island_modules"), content,
        )
        self.module_list = QWidget(self.modules_section)
        self.module_layout = QVBoxLayout(self.module_list)
        self.module_layout.setContentsMargins(8, 0, 8, 8)
        self.module_layout.setSpacing(8)
        self.module_cards: dict[str, _ModuleCard] = {
            module: _ModuleCard(module, self, self.module_list)
            for module in _MODULES
        }
        self._module_controls = {
            module: (card.toggle,)
            for module, card in self.module_cards.items()
        }
        self.modules_section.add_content(self.module_list)
        content_layout.addWidget(self.modules_section)
        self._render_modules()

        self.position_section = _SectionCard(text("island_placement"), content)
        application = QApplication.instance()
        screens = (
            screen_descriptors(application) if application is not None else []
        )
        self.screen_map = ScreenMap(theme_manager, self.position_section)
        self.screen_map.set_screens(screens)
        self.screen_watcher: ScreenWatcher | None = None
        self.screen_map.placementSelected.connect(
            self._placement_screen_selected,
        )
        self.position_section.add_content(self.screen_map)
        self.align_row, self.align = self._segmented_row(
            "island_align",
            "island_align_description",
            ("island_align_start", "island_align_center", "island_align_end"),
            ("start", "center", "end"),
            self.settings.get("island_align"),
            "island_align",
        )
        self.position_section.add_row(self.align_row)
        self.distance_row, self.distance, self.distance_value = self._slider_row(
            "island_distance",
            "island_distance_description",
            "island_offset_dp",
            ISLAND_OFFSET_MIN_DP,
            ISLAND_OFFSET_MAX_DP,
            1,
            " dp",
        )
        self.position_section.add_row(self.distance_row)
        self.shift_row, self.shift, self.shift_value = self._slider_row(
            "island_shift",
            "island_shift_description",
            "island_offset_along_dp",
            ISLAND_OFFSET_ALONG_MIN_DP,
            ISLAND_OFFSET_ALONG_MAX_DP,
            1,
            " dp",
        )
        self.position_section.add_row(self.shift_row)
        self.lock_row = self._toggle_row(
            "island_lock", "island_lock_description", "island_locked",
        )
        self.position_section.add_row(self.lock_row)
        self.shape_row, self.shape = self._segmented_row(
            "island_shape",
            "island_shape_description",
            (
                "island_shape_auto", "island_shape_pill",
                "island_shape_rounded", "island_shape_notch",
            ),
            ("auto", "pill", "rounded", "notch"),
            self.settings.get("island_shape"),
            "island_shape",
        )
        self.position_section.add_row(self.shape_row)
        self.expanded_size_row, self.expanded_size = self._segmented_row(
            "island_expanded_size",
            "island_expanded_size_description",
            (
                "island_size_small", "island_size_medium",
                "island_size_large",
            ),
            ("small", "medium", "large"),
            self.settings.get("island_size_preset"),
            "island_size_preset",
        )
        self.position_section.add_row(self.expanded_size_row)
        self.reset_position = QPushButton(text("island_position_reset"))
        self.reset_position.setAccessibleName(text("island_position_reset"))
        self.reset_position.clicked.connect(self._reset_position)
        reset_row = QWidget(self.position_section)
        reset_layout = QHBoxLayout(reset_row)
        reset_layout.setContentsMargins(16, 0, 16, 8)
        reset_layout.addStretch(1)
        reset_layout.addWidget(self.reset_position)
        self.position_section.add_content(reset_row)
        content_layout.addWidget(self.position_section)
        self._sync_placement_controls()
        content_layout.addStretch(1)

        self.theme_manager.theme_changed.connect(self._sync_theme)
        self._sync_theme(self.theme_manager.theme)
        self._sync_values()
        self._layout_style_tiles()
        self._sync_style_selection()
        if brightness_reader is not None:
            try:
                available = brightness_reader() is not None
            except Exception:
                available = False
            self.set_brightness_available(available)
        self._schedule_visual_tab_order()
    def _start_settings_watcher(self) -> None:
        path = getattr(self.settings, "path", None)
        if path is None or self._settings_watcher is not None:
            return
        try:
            watcher = SettingsWatcher(path, interval_ms=150)
        except Exception:
            return
        watcher.changed.connect(self._external_settings_changed)
        self._settings_watcher = watcher

    def _privacy_status_job(self):
        status = read_privacy_status()
        return {
            "available": status.available,
            "camera": status.camera,
            "microphone": status.microphone,
        }

    def _request_conflict_scan(self) -> None:
        if self.settings.get("island_enabled") is not True:
            self._show_conflict(None)
            return
        application = QApplication.instance()
        screens = (
            screen_descriptors(application) if application is not None else []
        )
        if not screens:
            return
        scale = self.settings.get("island_scale")
        if isinstance(scale, bool) or not isinstance(scale, int):
            scale = ISLAND_PERCENT_SCALE
        spec = style_for(self.settings.get("island_style"))
        size = island_size(
            IslandState.COMPACT,
            scale=scale,
            style_id=spec.id,
        )
        placement = Placement(
            monitor=self.settings.get("island_monitor"),
            edge=self.settings.get("island_edge"),
            align=self.settings.get("island_align"),
            offset_dp=self.settings.get("island_offset_dp"),
            along_dp=self.settings.get("island_offset_along_dp"),
            shape=self.settings.get("island_shape"),
            size_preset=self.settings.get("island_size_preset"),
        )
        try:
            rect = compute_rect(
                placement, screens, (size.width, size.height),
            )
        except (TypeError, ValueError):
            return
        ignored = self.settings.get("island_conflict_ignored")
        self._conflict_scan_input = (
            rect,
            tuple(ignored) if isinstance(ignored, list) else (),
            scale / ISLAND_PERCENT_SCALE,
            os.getpid(),
        )
        self._awareness_worker.request({"t": "conflicts"})

    def _conflict_scan_job(self):
        scan_input = self._conflict_scan_input
        if scan_input is None:
            return []
        rect, ignored, scale, current_pid = scan_input
        return list(conflicting_executables(
            list_windows(),
            rect,
            ignored,
            scale=scale,
            current_pid=current_pid,
        ))

    def _show_conflict(self, executable: str | None) -> None:
        if not executable:
            if self.conflict_banner is not None:
                self.conflict_host_layout.removeWidget(self.conflict_banner)
                self.conflict_banner.deleteLater()
                self.conflict_banner = None
            self.conflict_host.hide()
            return
        if self.conflict_banner is not None:
            if self.conflict_banner.message.text() == conflict_message(executable):
                return
            self.conflict_host_layout.removeWidget(self.conflict_banner)
            self.conflict_banner.deleteLater()
        actions = (
            (
                text("island_conflict_left"),
                lambda: self._move_to_top("start"),
            ),
            (
                text("island_conflict_right"),
                lambda: self._move_to_top("end"),
            ),
            (
                text("island_conflict_hide"),
                lambda: self._save("island_enabled", False),
            ),
            (
                text("island_conflict_ignore"),
                lambda name=executable: self._ignore_conflict(name),
            ),
        )
        self.conflict_banner = Banner(
            conflict_message(executable),
            self.theme_manager,
            actions,
            self.conflict_host,
            variant="warning",
        )
        self.conflict_host_layout.addWidget(self.conflict_banner)
        self.conflict_host.show()

    def _move_to_top(self, alignment: str) -> None:
        self._save_placement({
            "island_edge": "top",
            "island_align": alignment,
        })
        self._request_conflict_scan()

    def _ignore_conflict(self, executable: str) -> None:
        ignored = self.settings.get("island_conflict_ignored")
        names = list(ignored) if isinstance(ignored, list) else []
        names.append(executable)
        self._save("island_conflict_ignored", names)
        self._show_conflict(None)

    def _awareness_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("ok") is not True:
            return
        if response.get("t") == "visible_apps":
            value = response.get("value")
            if isinstance(value, list):
                self._running_app_names = [
                    name for name in value
                    if isinstance(name, str) and name
                ]
                self._sync_hide_app_list()
        elif response.get("t") == "privacy":
            value = response.get("value")
            available = isinstance(value, dict) and value.get("available") is True
            self.privacy_status.setText(
                ""
                if available
                else text("island_privacy_unavailable")
            )
            self.privacy_status.setVisible(not available)
        elif response.get("t") == "conflicts":
            value = response.get("value")
            executable = (
                value[0]
                if isinstance(value, list)
                and value
                and isinstance(value[0], str)
                else None
            )
            self._show_conflict(executable)

    def _sync_hide_app_list(self) -> None:
        configured = self.settings.get("island_hide_apps")
        hidden = {
            name.casefold() for name in configured
            if isinstance(name, str)
        } if isinstance(configured, list) else set()
        names = list(self._running_app_names)
        names.extend(
            name for name in configured
            if isinstance(name, str)
            and name.casefold() not in {item.casefold() for item in names}
        )
        self.hide_apps_list.blockSignals(True)
        self.hide_apps_list.clear()
        for name in names:
            item = QListWidgetItem(name, self.hide_apps_list)
            item.setFlags(
                item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(
                Qt.CheckState.Checked
                if name.casefold() in hidden
                else Qt.CheckState.Unchecked
            )
        self.hide_apps_list.blockSignals(False)

    def _save_hide_apps(self, names: list[str]) -> None:
        cleaned = []
        seen = set()
        for name in names:
            if (
                not isinstance(name, str)
                or not name
                or "/" in name
                or "\\" in name
                or name in {".", ".."}
                or name.casefold() in seen
            ):
                continue
            cleaned.append(name)
            seen.add(name.casefold())
        self._save("island_hide_apps", cleaned)
        self._sync_hide_app_list()

    def _hide_app_item_changed(self, _item) -> None:
        selected = [
            self.hide_apps_list.item(index).text()
            for index in range(self.hide_apps_list.count())
            if self.hide_apps_list.item(index).checkState()
            is Qt.CheckState.Checked
        ]
        self._save_hide_apps(selected)

    def _add_hide_app(self) -> None:
        name = self.hide_apps_input.text().strip()
        if not name or "/" in name or "\\" in name:
            return
        configured = self.settings.get("island_hide_apps")
        names = list(configured) if isinstance(configured, list) else []
        if name.casefold() not in {
            item.casefold() for item in names if isinstance(item, str)
        }:
            names.append(name)
        self._save_hide_apps(names)
        self.hide_apps_input.clear()

    def _external_settings_changed(self, values: object) -> None:
        if not isinstance(values, dict):
            return
        signature = (
            values.get("island_style"),
            values.get("island_scale"),
            values.get("island_modules"),
            values.get("ui_reduce_motion"),
            values.get("island_enabled"),
            values.get("island_tab_icons"),
            values.get("island_idle_style"),
            values.get("island_priority_mode"),
            values.get("island_open_on"),
            values.get("island_bar_volume"),
            values.get("island_bar_brightness"),
            values.get("island_hide_fullscreen"),
            values.get("island_visibility"),
            values.get("island_autohide_s"),
            values.get("island_hide_apps"),
            values.get("island_hide_from_capture"),
            values.get("island_blur"),
            values.get("island_smart_glass"),
            values.get("island_privacy_dots"),
            values.get("game_mode"),
            values.get("game_mode_strip"),
            values.get("island_conflict_ignored"),
            values.get("island_edge"),
            values.get("island_align"),
            values.get("island_offset_dp"),
            values.get("island_offset_along_dp"),
            values.get("island_monitor"),
            values.get("island_locked"),
            values.get("island_shape"),
            values.get("island_size_preset"),
        )
        if signature == self._last_external_signature:
            return
        self._last_external_signature = signature
        previous_style = self.settings.get("island_style")
        self.settings.data = dict(values)
        self._syncing = True
        try:
            self.visible_toggle.blockSignals(True)
            self.visible_toggle.setChecked(
                self.settings.get("island_enabled") is True
            )
            self.visible_toggle.blockSignals(False)
            self._order = self._enabled_modules()
            self._render_modules()
            self._sync_style_selection()
            self.scale.blockSignals(True)
            scale = self.settings.get("island_scale")
            if isinstance(scale, int) and not isinstance(scale, bool):
                self.scale.setValue(scale)
                self.scale_value.setText(f"{scale}%")
                self.scale_value.setAccessibleName(f"{scale}%")
            self.scale.blockSignals(False)
            motion = self.settings.get("ui_reduce_motion")
            for value, button in zip(
                ("system", "on", "off"), self.reduce_motion.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == motion)
                button.blockSignals(False)
            tab_icons = self.settings.get("island_tab_icons")
            for value, button in zip(
                ("icons", "labels"), self.tab_style.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == tab_icons)
                button.blockSignals(False)
            idle = self.settings.get("island_idle_style")
            for value, button in zip(
                ("compact", "minimal"), self.idle.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == idle)
                button.blockSignals(False)
            priority = self.settings.get("island_priority_mode")
            for value, button in zip(
                ("auto", "order"), self.priority.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == priority)
                button.blockSignals(False)
            open_on = self.settings.get("island_open_on")
            for value, button in zip(
                ("click", "hover"), self.open_on.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == open_on)
                button.blockSignals(False)
            visibility = self.settings.get("island_visibility")
            for value, button in zip(
                ("always", "auto_hide", "edge_reveal", "when_active"),
                self.visibility.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(value == visibility)
                button.blockSignals(False)
            for value, button in zip(
                ("off", "auto"), self.blur.buttons,
            ):
                button.blockSignals(True)
                button.setChecked(
                    value == self.settings.get("island_blur")
                )
                button.blockSignals(False)
            self.autohide.blockSignals(True)
            self.autohide.setValue(self.settings.get("island_autohide_s"))
            self.autohide_value.setText(
                f"{self.settings.get('island_autohide_s')} s"
            )
            self.autohide.blockSignals(False)
            for toggle, key in (
                (self.volume_bar_toggle, "island_bar_volume"),
                (self.brightness_bar_toggle, "island_bar_brightness"),
                (self.hide_fullscreen_row.toggle, "island_hide_fullscreen"),
                (self.capture_toggle, "island_hide_from_capture"),
                (self.smart_glass_toggle, "island_smart_glass"),
                (self.privacy_toggle, "island_privacy_dots"),
                (self.game_mode_toggle, "game_mode"),
                (self.game_strip_toggle, "game_mode_strip"),
            ):
                toggle.blockSignals(True)
                toggle.setChecked(self.settings.get(key) is True)
                toggle.blockSignals(False)
            self._sync_hide_app_list()
        finally:
            self._syncing = False
        self._sync_values()
        self._sync_placement_controls()
        if self.settings.get("island_style") != previous_style:
            self.preview_stage.crossfade()
        self._schedule_visual_tab_order()

    def closeEvent(self, event) -> None:
        self._stop_settings_watcher()
        self._stop_screen_watcher()
        super().closeEvent(event)

    def _stop_settings_watcher(self) -> None:
        if self._settings_watcher is not None:
            self._settings_watcher.stop()
            self._settings_watcher = None

    @property
    def preview(self):
        return self.preview_stage.island_view.preview

    def on_show(self) -> None:
        self._start_settings_watcher()
        self._start_screen_watcher()
        self.preview_stage.set_page_visible(True)

    def on_hide(self) -> None:
        self._stop_settings_watcher()
        self._stop_screen_watcher()
        self.preview_stage.set_page_visible(False)

    def _start_screen_watcher(self) -> None:
        application = QApplication.instance()
        if application is not None and self.screen_watcher is None:
            self.screen_watcher = ScreenWatcher(
                application, self._screens_changed,
            )

    def _stop_screen_watcher(self) -> None:
        if self.screen_watcher is not None:
            self.screen_watcher.stop()
            self.screen_watcher = None

    def _screens_changed(self) -> None:
        application = QApplication.instance()
        screens = (
            screen_descriptors(application) if application is not None else []
        )
        self.screen_map.set_screens(screens)
        self._sync_placement_controls()
        self._request_conflict_scan()

    def _placement_from_settings(self) -> Placement:
        monitor = self.settings.get("island_monitor")
        if not isinstance(monitor, (str, dict)):
            monitor = "primary"
        edge = self.settings.get("island_edge")
        align = self.settings.get("island_align")
        offset = self.settings.get("island_offset_dp")
        along = self.settings.get("island_offset_along_dp")
        shape = self.settings.get("island_shape")
        size = self.settings.get("island_size_preset")
        if not isinstance(offset, int) or isinstance(offset, bool):
            offset = ISLAND_OFFSET_DP
        if not isinstance(along, int) or isinstance(along, bool):
            along = 0
        if not isinstance(shape, str) or shape not in {
            "auto", "pill", "rounded", "notch",
        }:
            shape = "auto"
        if not isinstance(size, str) or size not in {
            "small", "medium", "large",
        }:
            size = "medium"
        effective_shape = shape_for(
            style_for(self.settings.get("island_style")), shape,
        )
        return Placement(
            monitor=monitor,
            edge=edge if edge in {"top", "right", "bottom", "left"} else "top",
            align=align if align in {"start", "center", "end"} else "center",
            offset_dp=offset,
            along_dp=along,
            shape=(
                effective_shape if effective_shape in {
                    "auto", "pill", "rounded", "notch",
                } else "auto"
            ),
            size_preset=size,
        )

    def _sync_placement_controls(self) -> None:
        if not hasattr(self, "screen_map"):
            return
        placement = self._placement_from_settings()
        self.screen_map.set_placement(placement)
        for control, selected, choices in (
            (self.align, placement.align, ("start", "center", "end")),
            (self.shape, placement.shape, ("auto", "pill", "rounded", "notch")),
            (
                self.expanded_size, placement.size_preset,
                ("small", "medium", "large"),
            ),
        ):
            for value, button in zip(choices, control.buttons):
                button.blockSignals(True)
                button.setChecked(value == selected)
                button.blockSignals(False)
        for slider, value, label in (
            (self.distance, placement.offset_dp, self.distance_value),
            (self.shift, placement.along_dp, self.shift_value),
        ):
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
            label.setText(self._format_value(slider.value(), " dp"))
            label.setAccessibleName(label.text())
        self.lock_row.toggle.blockSignals(True)
        self.lock_row.toggle.setChecked(
            self.settings.get("island_locked") is True,
        )
        self.lock_row.toggle.blockSignals(False)

    def _placement_screen_selected(self, monitor: object, edge: str) -> None:
        if not isinstance(monitor, dict) or edge not in {
            "top", "right", "bottom", "left",
        }:
            return
        self._save_placement({
            "island_monitor": monitor,
            "island_edge": edge,
        })

    def _save_placement(self, values: dict) -> None:
        saved = self.settings.update_atomically(values)
        self.settings.data = saved
        self._sync_placement_controls()
        self.preview_stage.sync_settings()

    def _reset_position(self) -> None:
        self.settings.data = reset_island_position(self.settings)
        self._sync_placement_controls()
        self.preview_stage.sync_settings()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_style_tiles()
        QTimer.singleShot(0, self._layout_style_tiles)
        self._schedule_visual_tab_order()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._schedule_visual_tab_order()
        self._awareness_worker.request({"t": "visible_apps"})
        self._awareness_worker.request({"t": "privacy"})
        self._request_conflict_scan()
        self.conflict_timer.start()

    def hideEvent(self, event) -> None:
        self.conflict_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self.conflict_timer.stop()
        self._awareness_worker.stop()
        super().closeEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in {
            QEvent.Type.FontChange,
            QEvent.Type.ApplicationFontChange,
        }:
            self._schedule_visual_tab_order()

    def _schedule_visual_tab_order(self) -> None:
        window = self.window()

        def relayout() -> None:
            for widget in (window, *window.findChildren(QWidget)):
                layout = widget.layout()
                if layout is not None:
                    layout.activate()
            QTimer.singleShot(
                0, lambda: set_visual_tab_order(window),
            )

        QTimer.singleShot(0, relayout)

    def _enabled_modules(self) -> list[str]:
        configured = self.settings.get("island_modules")
        enabled = [
            item for item in configured
            if item in _MODULES
        ] if isinstance(configured, list) else list(_MODULES)
        return enabled or ["phone"]

    def _layout_style_tiles(self) -> None:
        if not hasattr(self, "style_grid"):
            return
        viewport_width = self.scroll.viewport().width()
        if viewport_width <= 0:
            return
        self.style_grid_widget.setMaximumWidth(viewport_width)
        width = max(1, viewport_width - 32)
        columns = max(1, min(5, (width + 12) // (168 + 12)))
        for tile in self.style_buttons:
            self.style_grid.removeWidget(tile)
        for index, tile in enumerate(self.style_buttons):
            self.style_grid.addWidget(
                tile, index // columns, index % columns, 1, 1,
            )
            tile.show()
        for column in range(5):
            self.style_grid.setColumnStretch(
                column, 1 if column < columns else 0,
            )

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.scroll.viewport()
            and event.type() == QEvent.Type.Resize
        ):
            QTimer.singleShot(0, self._layout_style_tiles)
        return super().eventFilter(watched, event)

    def _slider_row(
        self, title_key, description_key, setting_key, minimum, maximum,
        step, suffix,
    ):
        row = SettingsRow(text(title_key), text(description_key), self)
        slider = Slider(row)
        slider.setRange(minimum, maximum)
        slider.setSingleStep(step)
        slider.setPageStep(step)
        value = self.settings.get(setting_key)
        if isinstance(value, bool) or not isinstance(value, int):
            value = 0 if minimum < 0 else minimum
        slider.setValue(value)
        slider.setAccessibleName(text(title_key))
        value_label = QLabel(self._format_value(slider.value(), suffix))
        value_label.setAccessibleName(value_label.text())
        value_label.setMinimumWidth(48)
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        controls = QWidget(row)
        controls_layout = QHBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(8)
        controls_layout.addWidget(slider)
        controls_layout.addWidget(value_label)

        def changed(selected: int) -> None:
            value_label.setText(self._format_value(selected, suffix))
            value_label.setAccessibleName(value_label.text())
            self._save(setting_key, int(selected))

        slider.valueChanged.connect(changed)
        row.layout().addWidget(controls)
        row.control_group = controls
        if setting_key == "island_hover_delay_ms":
            self.hover_row = row
        return row, slider, value_label

    @staticmethod
    def _format_value(value: int, suffix: str) -> str:
        return f"{value}{suffix}"

    def _segmented_row(
        self, title_key, description_key, label_keys, values, selected,
        setting_key,
    ):
        row = SettingsRow(text(title_key), text(description_key), self)
        control = SegmentedControl(
            [text(key) for key in label_keys], row,
        )
        for button, value in zip(control.buttons, values):
            button.setChecked(value == selected)
            button.clicked.connect(
                lambda _checked=False, selected_value=value:
                self._segmented_changed(setting_key, selected_value)
            )
        row.layout().addWidget(control)
        return row, control

    def _toggle_row(self, title_key, description_key, setting_key):
        row = SettingsRow(
            text(title_key), text(description_key), self,
        )
        toggle = Toggle(parent=row)
        toggle.setAccessibleName(text(title_key))
        toggle.setChecked(self.settings.get(setting_key) is True)
        toggle.toggled.connect(
            lambda value: self._save(setting_key, bool(value))
        )
        row.layout().addWidget(toggle)
        row.toggle = toggle
        return row

    def _segmented_changed(self, setting_key: str, selected: str) -> None:
        self._save(setting_key, selected)
        if setting_key == "island_open_on":
            self.behaviour.set_row_visible(
                self.hover_row, selected == "hover",
            )
            self.preview_stage.sync_settings()
            self._schedule_visual_tab_order()
        elif setting_key == "island_tab_icons":
            self.preview_stage.sync_settings()

    def _visibility_changed(self, enabled: bool) -> None:
        self._save("island_enabled", bool(enabled))
        self._sync_status()

    def _sync_status(self) -> None:
        enabled = self.settings.get("island_enabled") is True
        label = text("island_status_on" if enabled else "island_status_off")
        self.status_pill.setText(label)
        self.status_pill.setAccessibleName(label)
        self.status_pill.set_status("connected" if enabled else "waiting")

    def _sync_values(self) -> None:
        self.hover_row.setVisible(
            self.settings.get("island_open_on") == "hover",
        )
        self.hover_separator.setVisible(
            self.settings.get("island_open_on") == "hover",
        )
        self._sync_status()
        self.preview_stage.sync_settings()

    def _sync_theme(self, theme: Theme) -> None:
        self.look_name.setText(theme.name)
        self.look_name.setAccessibleName(theme.name)
        self.look_swatch.setStyleSheet(
            f"background: {theme.colors['accent']};"
            f"border: 1px solid {theme.colors['line']};"
            f"border-radius: {theme.shape.small}px;"
        )
        for tile in self.style_buttons:
            tile.mini_stage.update()
            tile.update()
        self.preview_stage.update()

    def set_brightness_available(self, available: bool) -> None:
        self.brightness_available = bool(available)
        if hasattr(self, "preview_stage"):
            self.preview_stage.set_brightness_available(available)

    def _selected_style_id(self) -> str:
        return style_for(self.settings.get("island_style")).id

    def _sync_style_selection(self) -> None:
        selected = self.settings.get("island_style")
        valid = isinstance(selected, str) and selected in self.style_tiles
        self.style_group.setExclusive(False)
        for style_id, tile in self.style_tiles.items():
            tile.setChecked(valid and style_id == selected)
            tile._sync_selected()
        self.style_group.setExclusive(True)
        spec = style_for(selected)
        self.selected_style_label.setText(text(spec.summary_key))
        self.selected_style_label.setAccessibleName(
            text(spec.name_key) + ". " + text(spec.summary_key)
        )

    def _style_tile_toggled(self, style_id: str, checked: bool) -> None:
        tile = self.style_tiles.get(style_id)
        if tile is not None:
            tile._sync_selected(checked)

    def _select_style(self, style_id: str) -> None:
        spec = style_for(style_id)
        previous_style = self.settings.get("island_style")
        tile = self.style_tiles[spec.id]
        if previous_style == spec.id:
            if not tile.isChecked():
                self._sync_style_selection()
            return
        self._save("island_style", spec.id)
        self._sync_style_selection()
        self.preview_stage.crossfade()
        self.toast = Toast(text("island_style_changed"), self, show_undo=True)
        self.toast.undo_requested.connect(
            lambda: self._undo_style(previous_style),
        )
        self.style_section.layout().addWidget(self.toast)
        self.toast.show()
        QTimer.singleShot(8000, self.toast.hide)

    def _select_float(self) -> None:
        self._select_style("float")

    def _undo_style(self, previous_style) -> None:
        self._save("island_style", previous_style)
        self._sync_style_selection()
        self.preview_stage.crossfade()

    def _undo_float_style(self, previous_style) -> None:
        self._undo_style(previous_style)

    def _match_colours(self) -> None:
        spec = style_for(self.settings.get("island_style"))
        from ...core.theme.model import Overrides as _Overrides
        result = self.theme_manager.apply(spec.suggested_look, _Overrides())
        if result.rejected:
            return
        self.settings.set("look_id", spec.suggested_look)
        self.settings.set("look_accent", None)
        self.settings.set("look_material", None)
        self.settings.set("look_roundness", None)
        self.settings.save()
        self._sync_theme(self.theme_manager.theme)
        self.match_colours_button.setAccessibleDescription(
            text("island_match_colours_changed").format(
                name=self.theme_manager.theme.name,
            )
        )

    def _open_looks(self) -> None:
        if self.navigate is not None:
            self.navigate("looks")

    def _render_modules(self) -> None:
        while self.module_layout.count():
            item = self.module_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
        display_order = [
            *self._order,
            *(module for module in _MODULES if module not in self._order),
        ]
        for module in display_order:
            card = self.module_cards[module]
            card.set_position(
                self._order.index(module) + 1 if module in self._order else None,
            )
            card.toggle.blockSignals(True)
            card.toggle.setChecked(module in self._order)
            card.toggle.blockSignals(False)
            self.module_layout.addWidget(card)
            card.show()

    def _module_toggled(self, module: str, checked: bool) -> None:
        card = self.module_cards[module]
        if checked:
            if module not in self._order:
                self._order.append(module)
        else:
            if len(self._order) <= 1:
                card.toggle.blockSignals(True)
                card.toggle.setChecked(True)
                card.toggle.blockSignals(False)
                card.toggle.setToolTip(text("island_module_last_enabled"))
                card.toggle.setAccessibleDescription(
                    text("island_module_last_enabled")
                )
                return
            self._order = [item for item in self._order if item != module]
        card.toggle.setToolTip(text("island_module_toggle_help"))
        card.toggle.setAccessibleDescription(text("island_module_toggle_help"))
        self._save("island_modules", list(self._order))
        self._render_modules()
        self._schedule_visual_tab_order()

    def _move_module(self, module: str, delta: int) -> None:
        if module not in self._order:
            return
        index = self._order.index(module)
        target = index + delta
        if target < 0 or target >= len(self._order):
            return
        self._order[index], self._order[target] = (
            self._order[target], self._order[index],
        )
        self._save("island_modules", list(self._order))
        self._render_modules()
        self._schedule_visual_tab_order()

    def _reorder_module(self, source: str, target: str) -> None:
        if source not in self._order or target not in self._order:
            return
        source_index = self._order.index(source)
        target_index = self._order.index(target)
        if source_index == target_index:
            return
        self._order.pop(source_index)
        self._order.insert(target_index, source)
        self._save("island_modules", list(self._order))
        self._render_modules()

    def _save(self, key: str, value) -> None:
        placement_keys = {
            "island_edge", "island_align", "island_offset_dp",
            "island_offset_along_dp", "island_monitor", "island_locked",
            "island_shape", "island_size_preset",
        }
        if key in placement_keys:
            self.settings.data = self.settings.update_atomically({key: value})
            self._sync_placement_controls()
        else:
            self.settings.set(key, value)
            self.settings.save()
        self.preview_stage.sync_settings()
